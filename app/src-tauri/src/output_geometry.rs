use serde::{Deserialize, Serialize};

/// Request geometry only. Pixel rounding and EXIF orientation belong to the Python planner.
#[derive(Debug, Clone, Deserialize, PartialEq, Serialize)]
#[serde(tag = "mode", rename_all = "kebab-case", deny_unknown_fields)]
pub enum OutputGeometry {
    Scale {
        scale: u8,
    },
    Dimensions {
        width: Option<u32>,
        height: Option<u32>,
    },
    LongEdge {
        long_edge: u32,
    },
    Megapixels {
        megapixels: f64,
    },
    Physical {
        physical_width: Option<f64>,
        physical_height: Option<f64>,
        physical_unit: String,
        ppi: f64,
    },
    #[serde(rename = "restore-1x")]
    Restore1x,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrips_every_core_geometry_without_pixel_arithmetic() {
        for value in [
            serde_json::json!({"mode":"scale", "scale":2.0, "width":null}),
            serde_json::json!({"mode":"dimensions", "width":6}),
            serde_json::json!({"mode":"dimensions", "height":9}),
            serde_json::json!({"mode":"long-edge", "long_edge":10}),
            serde_json::json!({"mode":"megapixels", "megapixels":0.000192}),
            serde_json::json!({"mode":"physical", "physical_width":2.54, "physical_unit":"cm", "ppi":10}),
            serde_json::json!({"mode":"restore-1x"}),
        ] {
            let parsed = OutputGeometry::from_core(value).unwrap();
            assert_eq!(
                OutputGeometry::from_core(serde_json::to_value(&parsed).unwrap()).unwrap(),
                parsed
            );
            assert!(!parsed.arguments().unwrap().is_empty());
        }
        assert_eq!(
            OutputGeometry::Restore1x.arguments().unwrap(),
            vec!["--restore-1x"]
        );
    }

    #[test]
    fn rejects_incomplete_mixed_and_nonfinite_geometry() {
        for value in [
            serde_json::json!({"mode":"scale", "scale":3}),
            serde_json::json!({"mode":"scale", "scale":2, "width":100}),
            serde_json::json!({"mode":"dimensions"}),
            serde_json::json!({"mode":"dimensions", "width":0}),
            serde_json::json!({"mode":"long-edge", "long_edge":1.5}),
            serde_json::json!({"mode":"physical", "physical_width":2, "physical_unit":"cm"}),
            serde_json::json!({"mode":"restore-1x", "rounding":"half-up"}),
        ] {
            assert!(OutputGeometry::from_core(value).is_err());
        }
        assert!(
            OutputGeometry::Megapixels {
                megapixels: f64::INFINITY
            }
            .validate()
            .is_err()
        );
    }
}

impl OutputGeometry {
    pub fn validate(&self) -> Result<(), String> {
        let positive = |value: f64| value.is_finite() && value >= 0.000001;
        let valid = match self {
            Self::Scale { scale } => matches!(scale, 2 | 4),
            Self::Dimensions { width, height } => {
                (width.is_some() || height.is_some())
                    && width.is_none_or(|value| value > 0)
                    && height.is_none_or(|value| value > 0)
            }
            Self::LongEdge { long_edge } => *long_edge > 0,
            Self::Megapixels { megapixels } => positive(*megapixels),
            Self::Physical {
                physical_width,
                physical_height,
                physical_unit,
                ppi,
            } => {
                (physical_width.is_some() || physical_height.is_some())
                    && physical_width.is_none_or(positive)
                    && physical_height.is_none_or(positive)
                    && matches!(physical_unit.as_str(), "cm" | "mm" | "in")
                    && positive(*ppi)
            }
            Self::Restore1x => true,
        };
        if valid {
            Ok(())
        } else {
            Err("dimensions de sortie incomplètes ou hors limites".into())
        }
    }

    pub fn scale(&self) -> Option<u8> {
        match self {
            Self::Scale { scale } => Some(*scale),
            _ => None,
        }
    }

    pub fn arguments(&self) -> Result<Vec<String>, String> {
        self.validate()?;
        if matches!(self, Self::Restore1x) {
            return Ok(vec!["--restore-1x".into()]);
        }
        let value = serde_json::to_value(self).map_err(|error| error.to_string())?;
        let mut arguments = Vec::new();
        for (key, value) in value.as_object().ok_or("géométrie non structurée")? {
            if key == "mode" || value.is_null() {
                continue;
            }
            arguments.push(format!("--{}", key.replace('_', "-")));
            arguments.push(
                value
                    .as_str()
                    .map(str::to_owned)
                    .unwrap_or_else(|| value.to_string()),
            );
        }
        Ok(arguments)
    }

    pub fn from_core(mut value: serde_json::Value) -> Result<Self, String> {
        let object = value.as_object_mut().ok_or("géométrie de preuve absente")?;
        if object
            .remove("rounding")
            .is_some_and(|value| value != "nearest-ties-to-even")
        {
            return Err("règle d’arrondi non prise en charge".into());
        }
        object.retain(|_, value| !value.is_null());
        // Core encodes scale as 2.0/4.0, while the transport's shortcut is an integer.
        if object.get("mode").and_then(|value| value.as_str()) == Some("scale") {
            let scale = object.get("scale").and_then(|value| value.as_f64());
            if let Some(value) = scale.filter(|value| *value == 2.0 || *value == 4.0) {
                object.insert("scale".into(), serde_json::json!(value as u8));
            }
        }
        let result: Self = serde_json::from_value(value)
            .map_err(|error| format!("géométrie de preuve invalide : {error}"))?;
        result.validate()?;
        Ok(result)
    }
}
