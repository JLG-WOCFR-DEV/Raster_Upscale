import type { ComponentProps } from "react";

import { DeferredDialog } from "../DeferredDialog";
import { retryDialogImport } from "../retryDialogImport";
import type { AuditionDialog } from "./AuditionDialog";
import type { VariantComparisonDialog } from "./VariantComparisonDialog";

const auditionModule = retryDialogImport(() => import("./AuditionDialog"), "AuditionDialog");
const comparisonModule = retryDialogImport(
  () => import("./VariantComparisonDialog"),
  "VariantComparisonDialog",
);
const loadAudition = async () => ({ default: (await auditionModule()).AuditionDialog });
const loadComparison = async () => ({
  default: (await comparisonModule()).VariantComparisonDialog,
});

export function DeferredAuditionDialog(props: ComponentProps<typeof AuditionDialog>) {
  return (
    <DeferredDialog
      title="Tester une zone"
      load={loadAudition}
      dialogProps={props}
      onClose={props.onClose}
      trigger={props.trigger}
      portalContainer={props.portalContainer}
    />
  );
}

export function DeferredVariantComparisonDialog(
  props: ComponentProps<typeof VariantComparisonDialog>,
) {
  if (!props.trigger || props.variants.length < 2) return null;
  return (
    <DeferredDialog
      title={`Comparer ${props.variants.length} versions`}
      load={loadComparison}
      dialogProps={props}
      onClose={props.onClose}
      trigger={props.trigger}
      portalContainer={props.portalContainer}
    />
  );
}
