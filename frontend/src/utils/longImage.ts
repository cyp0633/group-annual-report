import type html2canvas from 'html2canvas-pro';

/** Laid out as on a phone, wherever it is made: that is where a long picture gets read. */
export const SHEET_WIDTH = 430;

const SCALE = 2.5;
const MAX_AREA = 16_777_216; // pixels in a canvas; Safari on an iPhone draws nothing beyond
const MAX_HEIGHT = 32_000; // Firefox stops at 32767

/** QQ's avatar server does not let a page read its pictures, and they would come out empty. */
function initialsForForeignPictures(sheet: HTMLElement) {
  sheet.querySelectorAll('img').forEach(img => {
    if (!img.src.startsWith('http') || new URL(img.src).origin === window.location.origin) return;
    const initial = document.createElement('span');
    initial.className = `${img.className} inline-flex items-center justify-center bg-[#33333A] font-bold text-white`;
    initial.textContent = img.alt.slice(0, 1);
    img.replaceWith(initial);
  });
}

const HAN = '\\p{Script=Han}';
const WESTERN = '[\\p{Script=Latin}\\p{Nd}%]';
const MEETING = new RegExp(`${HAN}(?=${WESTERN})|${WESTERN}(?=${HAN})`, 'gu');
const GAP = '\u200A'; // hair space

/**
 * The gap that `text-autospace` leaves between Chinese and Western letters, as a character.
 * html2canvas puts the browser's own gap on the wrong side of a number in another colour.
 */
function writeGaps(sheet: HTMLElement) {
  sheet.style.setProperty('text-autospace', 'no-autospace');
  const styles = sheet.ownerDocument.defaultView!;
  const blockOf = (node: Node) => {
    let el = node.parentElement!;
    while (el !== sheet && styles.getComputedStyle(el).display === 'inline') el = el.parentElement!;
    return el;
  };
  const walker = sheet.ownerDocument.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
  let before = ''; // the last letter on the same line of text
  let block: HTMLElement | null = null;
  while (walker.nextNode()) {
    const node = walker.currentNode as Text;
    if (!node.data) continue;
    const own = blockOf(node);
    if (own !== block) before = '';
    block = own;
    const text = before + node.data;
    before = [...node.data].pop()!;
    node.data = text.replace(MEETING, letter => letter + GAP).slice(text.length - node.data.length);
  }
}

/** One PNG of an element that is SHEET_WIDTH wide, as sharp as its length allows. */
export async function longImage(sheet: HTMLElement, background: string): Promise<Blob> {
  const options: NonNullable<Parameters<typeof html2canvas>[1]> = {
    backgroundColor: background,
    windowWidth: SHEET_WIDTH, // the breakpoints of the styles go by this
    scrollX: 0,
    scrollY: 0,
    useCORS: true,
    logging: false,
    // The page around the sheet need not be copied
    ignoreElements: el => el.parentElement === document.body && !el.contains(sheet),
    onclone: (_, copy) => {
      initialsForForeignPictures(copy);
      writeGaps(copy);
      // Only the copy has the height of the picture. The scale is read after this.
      const height = copy.offsetHeight + 1;
      options.scale = Math.min(SCALE, Math.sqrt(MAX_AREA / (SHEET_WIDTH * height)), MAX_HEIGHT / height);
    },
  };
  const { default: draw } = await import('html2canvas-pro'); // large, and few make a picture
  const canvas = await draw(sheet, options);
  const blob = await new Promise<Blob | null>(done => canvas.toBlob(done, 'image/png'));
  canvas.width = canvas.height = 0; // gives the memory back at once
  if (!blob) throw new Error('The canvas is too large for this browser');
  return blob;
}

export const dataUrl = (blob: Blob) => new Promise<string>((done, failed) => {
  const reader = new FileReader();
  reader.onload = () => done(reader.result as string);
  reader.onerror = () => failed(reader.error);
  reader.readAsDataURL(blob);
});

export function download(blob: Blob, name: string) {
  const link = document.createElement('a');
  link.download = name;
  link.href = URL.createObjectURL(blob);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}
