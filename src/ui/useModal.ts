import { useCallback, useContext, useEffect, useLayoutEffect, useRef, type RefObject } from 'react';
import { addDialogEntry } from './back';
import { Refused } from './refusal';

/** While `something` would be lost, or its end not seen, the browser asks before it leaves the app:
 * a reload, a closed tab, or Back to another site. */
export function useStay(something: boolean) {
  useEffect(() => {
    if (!something) return;
    const ask = (event: Event) => event.preventDefault();
    window.addEventListener('beforeunload', ask);
    return () => window.removeEventListener('beforeunload', ask);
  }, [something]);
}

/** Opens the dialog this ref is put on as the page's modal. Focus starts at `[data-autofocus]`, or
 * at the close button, and goes back to what opened the dialog, or to the page if that is gone. When
 * the browser closes it by itself it opens again, at the answer to an open `question` if there is one. */
export function useModal(question?: RefObject<HTMLElement | null>) {
  const dialog = useRef<HTMLDialogElement>(null);
  const refused = useContext(Refused) !== undefined;
  const begin = useCallback(() => {
    const shown = (selector: string) => [...dialog.current!.querySelectorAll<HTMLElement>(selector)].find((element) => !element.closest('[hidden]') && !element.matches(':disabled'));
    (question?.current ?? shown('[data-autofocus]') ?? shown('.booking-close'))?.focus();
  }, [question]);
  // Layout, not passive: the browser ignores the page behind until the dialog closes, which has to
  // happen before React removes it.
  useLayoutEffect(() => {
    const element = dialog.current!;
    const opener = document.activeElement;
    // Chrome closes a dialog on a second Escape whatever the page says: only the page does.
    const open = () => { if (!element.open) { element.showModal(); begin(); } };
    open();
    addDialogEntry();
    element.addEventListener('close', open);
    return () => {
      element.removeEventListener('close', open);
      element.close();
      // Only what is on the page and can be used takes the focus.
      if (opener instanceof HTMLElement) opener.focus();
      if (document.activeElement !== opener || opener === document.body) document.getElementById('main')?.focus({ preventScroll: true });
    };
  }, [begin]);
  // What had the focus was hidden, or what is in the dialog came back.
  useLayoutEffect(begin, [begin, refused]);
  return dialog;
}
