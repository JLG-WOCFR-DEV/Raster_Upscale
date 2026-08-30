import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";

interface ActivePan {
  element: HTMLElement;
  pointerId: number;
  scrollLeft: number;
  scrollTop: number;
  x: number;
  y: number;
}

function isSpaceKey(event: Pick<KeyboardEvent, "code" | "key">): boolean {
  return event.code === "Space" || event.key === " ";
}

function hasShortcutModifier(
  event: Pick<KeyboardEvent, "altKey" | "ctrlKey" | "metaKey" | "shiftKey">,
): boolean {
  return event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;
}

function protectedShortcutElement(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false;
  const interactive = target.closest(
    "input, textarea, select, button, a[href], [contenteditable]:not([contenteditable='false'])",
  );
  return Boolean(interactive && interactive.getAttribute("data-space-pan-control") !== "true");
}

function isProtectedShortcutContext(event: KeyboardEvent): boolean {
  const path = typeof event.composedPath === "function" ? event.composedPath() : [];
  if (protectedShortcutElement(event.target) || protectedShortcutElement(document.activeElement)) {
    return true;
  }
  return path.some(protectedShortcutElement);
}

export function preventSpaceScroll(event: ReactKeyboardEvent<HTMLElement>): void {
  if (
    !isSpaceKey(event.nativeEvent) ||
    event.defaultPrevented ||
    event.nativeEvent.isComposing ||
    hasShortcutModifier(event) ||
    protectedShortcutElement(event.target) ||
    event.nativeEvent.composedPath().some(protectedShortcutElement)
  ) {
    return;
  }
  event.preventDefault();
}

export function useSpacePressed(): boolean {
  const [pressed, setPressed] = useState(false);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (
        !isSpaceKey(event) ||
        event.defaultPrevented ||
        event.isComposing ||
        event.repeat ||
        hasShortcutModifier(event) ||
        isProtectedShortcutContext(event)
      ) {
        return;
      }
      setPressed(true);
    };
    const handleKeyUp = (event: KeyboardEvent) => {
      if (isSpaceKey(event)) setPressed(false);
    };
    const handleBlur = () => setPressed(false);

    window.addEventListener("keydown", handleKeyDown, true);
    window.addEventListener("keyup", handleKeyUp, true);
    window.addEventListener("blur", handleBlur);
    return () => {
      window.removeEventListener("keydown", handleKeyDown, true);
      window.removeEventListener("keyup", handleKeyUp, true);
      window.removeEventListener("blur", handleBlur);
    };
  }, []);

  return pressed;
}

export function useDragToPan({ enabled }: { enabled: boolean }) {
  const activePan = useRef<ActivePan | null>(null);
  const [dragging, setDragging] = useState(false);

  const finishPan = useCallback((releaseCapture: boolean) => {
    const active = activePan.current;
    if (!active) return;
    activePan.current = null;
    setDragging(false);
    if (releaseCapture && active.element.hasPointerCapture(active.pointerId)) {
      active.element.releasePointerCapture(active.pointerId);
    }
  }, []);

  useEffect(() => {
    const handleWindowBlur = () => finishPan(true);
    window.addEventListener("blur", handleWindowBlur);
    return () => {
      window.removeEventListener("blur", handleWindowBlur);
      const active = activePan.current;
      activePan.current = null;
      if (active?.element.hasPointerCapture(active.pointerId)) {
        active.element.releasePointerCapture(active.pointerId);
      }
    };
  }, [finishPan]);

  const onPointerDown = useCallback(
    (event: ReactPointerEvent<HTMLElement>) => {
      if (!enabled || event.button !== 0 || !event.isPrimary) return;
      const element = event.currentTarget;
      element.focus({ preventScroll: true });
      element.setPointerCapture(event.pointerId);
      activePan.current = {
        element,
        pointerId: event.pointerId,
        scrollLeft: element.scrollLeft,
        scrollTop: element.scrollTop,
        x: event.clientX,
        y: event.clientY,
      };
      setDragging(true);
      event.preventDefault();
    },
    [enabled],
  );

  const onPointerMove = useCallback((event: ReactPointerEvent<HTMLElement>) => {
    const active = activePan.current;
    if (!active || active.pointerId !== event.pointerId) return;
    active.element.scrollLeft = active.scrollLeft - (event.clientX - active.x);
    active.element.scrollTop = active.scrollTop - (event.clientY - active.y);
    event.preventDefault();
  }, []);

  const onPointerUp = useCallback(
    (event: ReactPointerEvent<HTMLElement>) => {
      if (activePan.current?.pointerId === event.pointerId) finishPan(true);
    },
    [finishPan],
  );

  const onPointerCancel = useCallback(
    (event: ReactPointerEvent<HTMLElement>) => {
      if (activePan.current?.pointerId === event.pointerId) finishPan(false);
    },
    [finishPan],
  );

  const onKeyDown = useCallback(
    (event: ReactKeyboardEvent<HTMLElement>) => {
      if (event.key === "Escape" && activePan.current) {
        finishPan(true);
        event.preventDefault();
        return;
      }
      preventSpaceScroll(event);
    },
    [finishPan],
  );

  return {
    dragging,
    panProps: {
      onKeyDown,
      onLostPointerCapture: () => finishPan(false),
      onPointerCancel,
      onPointerDown,
      onPointerMove,
      onPointerUp,
      tabIndex: 0,
    },
  };
}
