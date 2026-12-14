import { useEffect, useRef, useState } from "react";

// [Pace] About 120 characters per second at rest, like reading speed of a fast typist
const BASE_CHARS_PER_FRAME = 2;
// [Catch-Up] A large backlog is drained in roughly half a second so text never lags far behind
const CATCH_UP_RATIO = 0.06;

/**
 * Reveals streamed text at a steady pace instead of in the bursts the model sends.
 *
 * Fast models deliver an answer in a few large chunks, which reads as if it appeared all at
 * once. This hook shows the received text progressively, speeding up when it falls behind.
 *
 * @param target - Text received so far.
 * @param animate - Whether the text is being streamed. Text already complete when first shown
 *   (e.g. a reopened conversation) is displayed at once.
 * @returns The part of `target` to display now.
 */
export function useSmoothText(target: string, animate: boolean): string {
  const [shown, setShown] = useState(() => (animate ? 0 : target.length));
  const shownRef = useRef(shown);
  const targetRef = useRef(target);
  const frameRef = useRef<number | null>(null);
  // [Started Live] Only answers seen while streaming are animated, to the end of their text
  const [live, setLive] = useState(animate);
  if (animate && !live) setLive(true);

  useEffect(() => {
    targetRef.current = target;
    if (!live || target.length < shownRef.current) {
      // [Reset] A replaced or shorter text (regenerate, history load) is shown as it is
      shownRef.current = target.length;
      setShown(target.length);
      return;
    }
    if (frameRef.current !== null || shownRef.current >= target.length) return;

    const tick = () => {
      const goal = targetRef.current.length;
      const backlog = goal - shownRef.current;
      if (backlog <= 0) {
        frameRef.current = null;
        return;
      }
      const step = Math.max(BASE_CHARS_PER_FRAME, Math.ceil(backlog * CATCH_UP_RATIO));
      shownRef.current = Math.min(goal, shownRef.current + step);
      setShown(shownRef.current);
      frameRef.current = requestAnimationFrame(tick);
    };
    frameRef.current = requestAnimationFrame(tick);
  }, [target, live]);

  useEffect(
    () => () => {
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
    },
    [],
  );

  return target.slice(0, shown);
}
