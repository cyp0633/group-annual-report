"""
在对聚类效果产生疑惑时有用。可以抓出不同参数下的几个topic聚类结果，并限制输出为 64KB，方便扔进大模型进行分析，并找出哪个参数更好。
"""

import json
import os
import random
import argparse
import glob
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from analysis.pipeline.io import load_messages

DEFAULT_TARGET_SIZE = 64 * 1024  # 64KB

def get_messages_in_range(all_msgs, start_ts, end_ts):
    # Optimizable, but linear scan is acceptable for this scale
    subset = []
    # Assuming start_ts/end_ts are strings "YYYY-MM-DD HH:MM:SS" matching message format
    for m in all_msgs:
        if 'timestamp' in m and m['timestamp'] >= start_ts and m['timestamp'] <= end_ts:
            subset.append(m)
    return subset

def format_message(msg):
    return f"[{msg.get('timestamp','')}] {msg.get('sender_nickname', 'Unknown')}({msg.get('sender_qq', '')}): {msg.get('content', '')}\n"

def main():
    parser = argparse.ArgumentParser(description="Generate a sampling report for chat topic clustering results.")
    parser.add_argument('dirs', nargs='*', help="List of directories to compare. Defaults to all 'out_topics*' directories except 'bak'.")
    parser.add_argument('--input', default='messages.json', help="Path to a ChatLab JSONL export or messages.json.")
    parser.add_argument('--year', type=int, default=None, help="Only use messages sent in this year.")
    parser.add_argument('--limit', type=int, default=DEFAULT_TARGET_SIZE, help="Total report size limit in bytes.")
    parser.add_argument('--output', type=str, default="topic_sampling_report.md", help="Output filename.")
    args = parser.parse_args()

    # 1. Determine directories
    target_dirs = args.dirs
    if not target_dirs:
        # Default behavior: find all out_topics* excluding bak
        all_matches = glob.glob('out_topics*')
        target_dirs = [d for d in all_matches if os.path.isdir(d) and 'bak' not in d]
        target_dirs.sort()
    
    if not target_dirs:
        print("No input directories found.")
        return

    print(f"Processing directories: {target_dirs}")
    
    if not os.path.exists(args.input):
        print(f"Error: {args.input} not found.")
        return
    _, msgs = load_messages(args.input, year=args.year)
    if not msgs:
        return

    # 2. Allocate budget
    # Reserve some space for headers
    header_overhead = 100 * len(target_dirs)
    available_size = args.limit - header_overhead
    if available_size < 1024:
        available_size = 1024
    
    limit_per_dir = int(available_size / len(target_dirs))
    print(f"Size limit per directory: {limit_per_dir} bytes")

    report_content = []
    
    for d in target_dirs:
        dir_content = []
        dir_header = f"\n# Parameter Set: {d}\n\n"
        dir_content.append(dir_header)
        
        current_dir_size = len(dir_header.encode('utf-8'))
        
        # Load topic stats
        stats_path = os.path.join(d, 'topic_stats.json')
        seg_path = os.path.join(d, 'segments_with_topics.json')
        
        if not os.path.exists(seg_path):
            dir_content.append("(segments_with_topics.json not found)\n")
            report_content.extend(dir_content)
            continue

        topic_info = {}
        if os.path.exists(stats_path):
            try:
                with open(stats_path, 'r', encoding='utf-8') as f:
                    stats = json.load(f)
                    for item in stats:
                        topic_info[item['topic_id']] = item
            except Exception as e:
                print(f"Warning: Failed to load {stats_path}: {e}")
        
        # Load segments
        try:
            with open(seg_path, 'r', encoding='utf-8') as f:
                segments = json.load(f)
        except Exception as e:
            print(f"Error loading {seg_path}: {e}")
            continue

        # Group segments
        topic_segments = {}
        for seg in segments:
            tid = seg.get('topic_id')
            if tid is None or tid == -1: continue
            if tid not in topic_segments:
                topic_segments[tid] = []
            topic_segments[tid].append(seg)
        
        available_topics = list(topic_segments.keys())
        if not available_topics:
            dir_content.append("(No valid topics found)\n")
            report_content.extend(dir_content)
            continue
            
        # Sample topics (Prioritize those with info)
        # We want to show a variety. Let's shuffle.
        random.shuffle(available_topics)
        
        # Try to fill the budget
        for tid in available_topics:
            if current_dir_size >= limit_per_dir:
                break
            
            t_data = topic_info.get(tid, {})
            t_title = t_data.get('title', f"Topic {tid}")
            t_summary = t_data.get('summary', 'No summary')
            
            topic_buffer = f"## {t_title} (ID: {tid})\n**Summary**: {t_summary}\n\n"
            
            # Segments for this topic
            segs = topic_segments[tid]
            segs.sort(key=lambda x: x['start_ts'])
            
            # Add segments until topic is "large enough" or dir limit hit
            # We want to avoid one topic consuming the whole dir budget.
            # Let's cap one topic to e.g. 40% of the dir budget, unless it's the first one (if budget allows).
            topic_limit = max(limit_per_dir * 0.4, 2048) # Ensure at least 2KB per topic if possible
            topic_current_size = len(topic_buffer.encode('utf-8'))
            
            segments_added = 0
            for seg in segs:
                if current_dir_size + topic_current_size >= limit_per_dir:
                    break
                
                # Check soft topic limit. If we already added some segments and are over topic_limit, stop.
                if topic_current_size >= topic_limit and segments_added >= 1:
                    topic_buffer += "...(more segments truncated)...\n"
                    break

                seg_header = f"### Segment {segments_added+1} ({seg['start_ts']})\n"
                msgs_list = get_messages_in_range(msgs, seg['start_ts'], seg['end_ts'])
                
                if not msgs_list:
                    continue
                
                seg_buffer = seg_header
                # Add messages one by one, checking limit
                msgs_truncated = False
                for m in msgs_list:
                    msg_str = format_message(m)
                    
                    # Estimate size addition
                    added_len = len(msg_str.encode('utf-8'))
                    
                    # Check Global/Dir limit
                    if current_dir_size + topic_current_size + len(seg_buffer.encode('utf-8')) + added_len >= limit_per_dir:
                        msgs_truncated = True
                        break
                    
                    seg_buffer += msg_str
                
                if msgs_truncated:
                    seg_buffer += "...(remaining messages truncated)...\n"
                
                seg_buffer += "\n"
                topic_buffer += seg_buffer
                topic_current_size += len(seg_buffer.encode('utf-8'))
                segments_added += 1
                
                if msgs_truncated:
                    # If we truncated messages in a segment, stop adding segments to this topic
                    break
            
            if segments_added > 0:
                dir_content.append(topic_buffer)
                current_dir_size += len(topic_buffer.encode('utf-8'))

        report_content.extend(dir_content)

    with open(args.output, 'w', encoding='utf-8') as f:
        f.write("".join(report_content))

    print(f"Report generated: {args.output} (Size: {os.path.getsize(args.output)} bytes)")

if __name__ == '__main__':
    main()
