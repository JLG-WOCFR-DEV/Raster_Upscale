use serde::Serialize;

// Valeurs fixées par build.rs : version du manifeste, révision Git complète
// (vide si inconnue), état de l'arbre et date UTC de capture.
const APP_VERSION: &str = env!("CARGO_PKG_VERSION");
const BUILD_REVISION: &str = env!("RASTER_BUILD_REVISION");
const BUILD_TREE_STATE: &str = env!("RASTER_BUILD_TREE_STATE");
const BUILD_DATE_UTC: &str = env!("RASTER_BUILD_DATE_UTC");

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AppBuildIdentity {
    pub version: &'static str,
    pub revision: Option<&'static str>,
    pub tree_state: &'static str,
    pub build_date_utc: &'static str,
    pub label: String,
}

pub fn current() -> AppBuildIdentity {
    identity(
        APP_VERSION,
        BUILD_REVISION,
        BUILD_TREE_STATE,
        BUILD_DATE_UTC,
    )
}

fn identity(
    version: &'static str,
    revision: &'static str,
    tree_state: &'static str,
    build_date_utc: &'static str,
) -> AppBuildIdentity {
    let revision = (!revision.is_empty()).then_some(revision);
    let revision_label = revision.map_or("révision inconnue", |revision| &revision[..12]);
    // 2026-10-28T14:03:09Z → 2026-10-28 14:03 UTC
    let date_label = format!("{} {} UTC", &build_date_utc[..10], &build_date_utc[11..16]);
    let mut label = format!("{version} · {revision_label} · {date_label}");
    if tree_state == "dirty" {
        label.push_str(" · arbre modifié");
    }
    AppBuildIdentity {
        version,
        revision,
        tree_state,
        build_date_utc,
        label,
    }
}

#[tauri::command]
pub fn app_build_identity() -> AppBuildIdentity {
    current()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn injected_identity_is_complete_and_well_formed() {
        let identity = current();

        assert_eq!(identity.version, env!("CARGO_PKG_VERSION"));
        assert!(matches!(identity.tree_state, "clean" | "dirty" | "unknown"));
        assert_eq!(
            identity.revision.is_none(),
            identity.tree_state == "unknown"
        );
        if let Some(revision) = identity.revision {
            assert_eq!(revision.len(), 40);
            assert!(revision.bytes().all(|byte| byte.is_ascii_hexdigit()));
            assert!(identity.label.contains(&revision[..12]));
        }
        assert_eq!(identity.build_date_utc.len(), 20);
        assert!(identity.build_date_utc.ends_with('Z'));
        assert!(identity.label.starts_with(identity.version));
    }

    #[test]
    fn labels_distinguish_revision_tree_state_and_build_minute() {
        let clean = identity(
            "0.2.0",
            "0123456789abcdef0123456789abcdef01234567",
            "clean",
            "2026-10-28T14:03:09Z",
        );
        let dirty = identity(
            "0.2.0",
            "0123456789abcdef0123456789abcdef01234567",
            "dirty",
            "2026-10-28T14:03:09Z",
        );
        let unknown = identity("0.2.0", "", "unknown", "2026-10-28T14:03:09Z");

        assert_eq!(clean.label, "0.2.0 · 0123456789ab · 2026-10-28 14:03 UTC");
        assert_eq!(
            dirty.label,
            "0.2.0 · 0123456789ab · 2026-10-28 14:03 UTC · arbre modifié"
        );
        assert_eq!(unknown.revision, None);
        assert_eq!(
            unknown.label,
            "0.2.0 · révision inconnue · 2026-10-28 14:03 UTC"
        );
    }

    #[test]
    fn serializes_the_identity_for_the_interface() {
        let value = serde_json::to_value(current()).unwrap();

        assert_eq!(value["version"], env!("CARGO_PKG_VERSION"));
        assert_eq!(value["treeState"], BUILD_TREE_STATE);
        assert_eq!(value["buildDateUtc"], BUILD_DATE_UTC);
        assert_eq!(value["label"], current().label);
    }
}
