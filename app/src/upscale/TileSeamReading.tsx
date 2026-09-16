import * as stylex from "@stylexjs/stylex";

import { TILE_SEAM_LEGEND, tileSeamCopy, verifiedTileSeams } from "./tileSeams";
import type { TileSeams } from "./types";
import { upscaleStyles as styles } from "./upscaleStyles";

export function TileSeamReading({
  image,
  value,
}: {
  image: { height: number; width: number };
  value: TileSeams | null | undefined;
}) {
  const seams = verifiedTileSeams(value, image);
  if (!seams) return null;
  return (
    <details {...stylex.props(styles.difficultyMap)} data-tile-seam-reading="true">
      <summary {...stylex.props(styles.difficultySummary)}>Frontières de tuiles</summary>
      <p {...stylex.props(styles.difficultyLegend)}>{TILE_SEAM_LEGEND}</p>
      <p {...stylex.props(styles.difficultyLegend)}>{tileSeamCopy(seams)}</p>
    </details>
  );
}
