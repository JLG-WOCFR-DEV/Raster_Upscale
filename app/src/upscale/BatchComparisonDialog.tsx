import { Dialog } from "@base-ui/react/dialog";
import * as stylex from "@stylexjs/stylex";
import { X } from "lucide-react";
import { useRef, useState, type RefObject } from "react";

import { batchItemComparisonGeometry } from "./batchItemComparison";
import { batchQueueStyles as styles } from "./batchQueueStyles";
import { ComparisonViewer } from "./ComparisonViewer";
import { localImageUrl } from "./io";
import type { Dimensions } from "./UpscaleStage";
import type { UpscaleBatchItem } from "./types";
import { preventSpaceScroll } from "./useDragToPan";

export interface BatchComparisonSelection {
  item: UpscaleBatchItem;
  trigger: HTMLButtonElement;
}

export function BatchComparisonDialog({
  onClose,
  portalContainer,
  selection,
}: {
  onClose: () => void;
  portalContainer: RefObject<HTMLDivElement | null>;
  selection: BatchComparisonSelection | null;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  const item = selection?.item ?? null;
  const trigger = selection?.trigger ?? null;
  const geometry = item ? batchItemComparisonGeometry(item) : null;
  const [beforeDimensions, setBeforeDimensions] = useState<Dimensions | null>(() =>
    geometry ? { width: geometry.sourceWidth, height: geometry.sourceHeight } : null,
  );
  const [afterDimensions, setAfterDimensions] = useState<Dimensions | null>(() =>
    geometry?.resultWidth && geometry.resultHeight
      ? { width: geometry.resultWidth, height: geometry.resultHeight }
      : null,
  );

  if (!item?.outputPath || !geometry) return null;

  return (
    <Dialog.Root open onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal container={portalContainer}>
        <Dialog.Backdrop {...stylex.props(styles.comparisonBackdrop)} />
        <Dialog.Viewport {...stylex.props(styles.comparisonDialogViewport)}>
          <Dialog.Popup
            {...stylex.props(styles.comparisonDialogPopup)}
            finalFocus={() => trigger}
            initialFocus={() => title.current}
          >
            <header {...stylex.props(styles.comparisonDialogHeader)}>
              <div {...stylex.props(styles.comparisonDialogCopy)}>
                <Dialog.Title
                  ref={title}
                  {...stylex.props(styles.comparisonDialogTitle)}
                  tabIndex={-1}
                  onKeyDown={preventSpaceScroll}
                >
                  Comparer {item.fileName}
                </Dialog.Title>
                <Dialog.Description {...stylex.props(styles.comparisonDialogDescription)}>
                  {geometry.description}
                </Dialog.Description>
              </div>
              <Dialog.Close
                {...stylex.props(styles.comparisonDialogClose)}
                aria-label={`Fermer la comparaison de ${item.fileName}`}
              >
                <X aria-hidden="true" size={18} />
              </Dialog.Close>
            </header>
            <div {...stylex.props(styles.comparisonDialogBody)}>
              <ComparisonViewer
                before={{
                  image: { fileName: item.fileName, path: item.sourcePath },
                  previewUrl: localImageUrl(item.sourcePath),
                }}
                after={{
                  image: { fileName: item.fileName, path: item.outputPath },
                  previewUrl: localImageUrl(item.outputPath),
                }}
                beforeDimensions={beforeDimensions}
                afterDimensions={afterDimensions}
                onBeforeDimensions={setBeforeDimensions}
                onAfterDimensions={setAfterDimensions}
                scale={geometry.scale}
              />
            </div>
          </Dialog.Popup>
        </Dialog.Viewport>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
