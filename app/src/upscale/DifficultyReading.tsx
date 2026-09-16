import * as stylex from "@stylexjs/stylex";

import {
  DIFFICULTY_MAP_LEGEND,
  difficultyCalibrationCopy,
  difficultyRoiCopy,
  verifiedDifficultyMap,
} from "./difficultyMap";
import type { DifficultyMap } from "./types";
import { upscaleStyles as styles } from "./upscaleStyles";

export function DifficultyReading({ value }: { value: DifficultyMap | null | undefined }) {
  const map = verifiedDifficultyMap(value);
  if (!map) return null;
  return (
    <details {...stylex.props(styles.difficultyMap)} data-difficulty-reading="true">
      <summary {...stylex.props(styles.difficultySummary)}>Lecture haute fréquence</summary>
      <p {...stylex.props(styles.difficultyLegend)}>{DIFFICULTY_MAP_LEGEND}</p>
      {map.signals.length ? (
        <dl {...stylex.props(styles.difficultyList)}>
          {map.signals.map((signal) => (
            <div key={signal.signalId} {...stylex.props(styles.difficultyRow)}>
              <dt {...stylex.props(styles.difficultyTerm)}>{signal.label}</dt>
              <dd {...stylex.props(styles.difficultyValue)}>
                {signal.valueLabel} {signal.unit} · {difficultyCalibrationCopy(signal.calibration)}
                <span {...stylex.props(styles.difficultyHint)}>{signal.limitation}</span>
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {map.rois.length ? (
        <ul {...stylex.props(styles.difficultyRois)}>
          {map.rois.map((roi) => (
            <li key={roi.roiId}>{difficultyRoiCopy(roi)}</li>
          ))}
        </ul>
      ) : null}
    </details>
  );
}
