/**
 * Smooth ease-out-quartic scroll helper that decelerates gently to a target element.
 * Immediately cancels if the user scrolls, touches, clicks, or presses a key.
 */
export function smoothScrollToElement(
  el: HTMLElement | null,
  options?: {
    durationMs?: number;
    offsetPx?: number;
    highlightClass?: string;
  },
): void {
  if (!el || typeof window === 'undefined') return;

  const durationMs = options?.durationMs ?? 720;
  const offsetPx = options?.offsetPx ?? 78;
  const highlightClass = options?.highlightClass ?? 'results-highlight';

  const perfLite = document.documentElement.dataset.perf === 'lite';
  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

  const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
  const rawTarget = el.getBoundingClientRect().top + window.scrollY - offsetPx;
  const targetY = Math.max(0, Math.min(rawTarget, maxScroll));
  const startY = window.scrollY;
  const delta = targetY - startY;

  const triggerHighlight = () => {
    if (!highlightClass || perfLite || reducedMotion) return;
    el.classList.remove(highlightClass);
    // Force reflow so re-running extract replays the subtle pulse
    void el.offsetWidth;
    el.classList.add(highlightClass);
    window.setTimeout(() => el.classList.remove(highlightClass), 1300);
  };

  if (perfLite || reducedMotion || Math.abs(delta) < 4) {
    if (Math.abs(delta) >= 4) window.scrollTo(0, targetY);
    triggerHighlight();
    return;
  }

  let rafId = 0;
  let cancelled = false;
  const startTs = performance.now();

  const cleanup = () => {
    window.removeEventListener('wheel', onCancel);
    window.removeEventListener('touchstart', onCancel);
    window.removeEventListener('keydown', onCancel);
    window.removeEventListener('mousedown', onCancel);
  };

  const onCancel = () => {
    cancelled = true;
    if (rafId) window.cancelAnimationFrame(rafId);
    cleanup();
  };

  window.addEventListener('wheel', onCancel, { passive: true, once: true });
  window.addEventListener('touchstart', onCancel, { passive: true, once: true });
  window.addEventListener('keydown', onCancel, { passive: true, once: true });
  window.addEventListener('mousedown', onCancel, { passive: true, once: true });

  const step = (now: number) => {
    if (cancelled) return;
    const elapsed = now - startTs;
    const t = Math.min(1, elapsed / durationMs);
    // Ease-out quartic: fast start, very gentle deceleration to a stop
    const eased = 1 - Math.pow(1 - t, 4);
    window.scrollTo(0, startY + delta * eased);
    if (t < 1) {
      rafId = window.requestAnimationFrame(step);
    } else {
      cleanup();
      triggerHighlight();
    }
  };

  rafId = window.requestAnimationFrame(step);
}
