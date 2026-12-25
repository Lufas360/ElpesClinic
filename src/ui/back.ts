// An open dialog has an entry of its own in the browser's history, above the one of its page. Back
// then reaches the dialog, also when the page was opened straight from another site. The entry stays
// when the dialog closes, for the next one, and Back skips it.
const hasEntry = () => window.history.state?.dialog === true;
const pageBelow = () => hasEntry() ? window.location.hash : undefined;
let below = pageBelow(); // set while the browser is on such an entry

/** For a dialog that opens. */
export function addDialogEntry() {
  if (!hasEntry()) {
    // Back to the page's entry would scroll the page to where it was when this one was added.
    window.history.scrollRestoration = 'manual';
    window.history.pushState({ dialog: true }, '');
    window.history.scrollRestoration = 'auto';
  }
  below = pageBelow();
}

/** Goes where a link inside a dialog leads. When the browser does it, that counts as leaving the page
 * with the dialog open. */
export function follow(link: string) {
  if (window.location.hash !== link) window.history.pushState(null, '', link);
  below = pageBelow();
  window.dispatchEvent(new Event('follow'));
}

/** After the browser moved in its history. An open dialog is asked to leave, as Escape does: it can
 * ask first, or stay. Until then the page stays too, so the browser goes back to its entry, or to
 * the address that it `left`. */
export function wentBack(left?: string) {
  const toItsPage = !hasEntry() && below === window.location.hash;
  below = pageBelow();
  const dialog = document.querySelector('dialog[open]');
  if (!dialog) {
    if (toItsPage) window.history.back();
    return;
  }
  if (toItsPage) window.history.forward(); // browsers skip entries added without a click
  else if (left) window.history.pushState(null, '', left);
  else if (hasEntry()) return; // there again
  dialog.dispatchEvent(new Event('cancel', { cancelable: true }));
}
