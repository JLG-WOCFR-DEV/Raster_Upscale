use std::path::Path;
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};

// R16-09a : identité de build injectée, jamais saisie à la main. Le script de
// paquet fournit les trois valeurs pour que le reçu et l'app concordent ; un
// build direct les mesure avec Git.
const REVISION_ENV: &str = "RASTER_UPSCALE_BUILD_REVISION";
const TREE_STATE_ENV: &str = "RASTER_UPSCALE_BUILD_TREE_STATE";
const DATE_ENV: &str = "RASTER_UPSCALE_BUILD_DATE_UTC";

fn main() {
    tauri_build::build();
    for name in [REVISION_ENV, TREE_STATE_ENV, DATE_ENV, "SOURCE_DATE_EPOCH"] {
        println!("cargo:rerun-if-env-changed={name}");
    }
    let (revision, tree_state, date) = match injected_identity() {
        Some(identity) => identity,
        None => {
            watch_git_state();
            measured_identity()
        }
    };
    println!("cargo:rustc-env=RASTER_BUILD_REVISION={revision}");
    println!("cargo:rustc-env=RASTER_BUILD_TREE_STATE={tree_state}");
    println!("cargo:rustc-env=RASTER_BUILD_DATE_UTC={date}");
}

fn injected_identity() -> Option<(String, String, String)> {
    let values = [REVISION_ENV, TREE_STATE_ENV, DATE_ENV].map(|name| std::env::var(name).ok());
    match values {
        [None, None, None] => None,
        [Some(revision), Some(tree_state), Some(date)] => {
            let revision_valid = (revision.is_empty() && tree_state == "unknown")
                || (is_revision(&revision) && tree_state != "unknown");
            assert!(
                revision_valid && is_tree_state(&tree_state) && is_utc_timestamp(&date),
                "identité de build injectée invalide : {revision:?}, {tree_state:?}, {date:?}"
            );
            Some((revision, tree_state, date))
        }
        _ => panic!("{REVISION_ENV}, {TREE_STATE_ENV} et {DATE_ENV} vont ensemble"),
    }
}

fn measured_identity() -> (String, String, String) {
    let date = utc_timestamp(build_epoch_seconds());
    let Some(revision) = git(&["rev-parse", "HEAD"]).filter(|value| is_revision(value)) else {
        return (String::new(), "unknown".into(), date);
    };
    let tree_state = match git(&["status", "--porcelain"]) {
        Some(status) if status.is_empty() => "clean",
        Some(_) => "dirty",
        None => "unknown",
    };
    if tree_state == "unknown" {
        return (String::new(), "unknown".into(), date);
    }
    (revision, tree_state.into(), date)
}

fn watch_git_state() {
    // Ces chemins changent avec un commit, un changement de branche ou un
    // `git add`. Une modification non indexée hors de `src` n'est vue qu'au
    // build suivant qui relance ce script : le paquet passe donc par le script
    // de livraison, qui mesure l'arbre à chaque fois.
    println!("cargo:rerun-if-changed=src");
    let mut paths = vec!["HEAD".to_string(), "index".into(), "packed-refs".into()];
    if let Some(reference) = git(&["symbolic-ref", "-q", "HEAD"]) {
        paths.push(reference);
    }
    for path in paths {
        if let Some(resolved) = git(&["rev-parse", "--git-path", &path]) {
            if Path::new(&resolved).exists() {
                println!("cargo:rerun-if-changed={resolved}");
            }
        }
    }
}

fn git(args: &[&str]) -> Option<String> {
    let output = Command::new("git").args(args).output().ok()?;
    output
        .status
        .success()
        .then(|| String::from_utf8(output.stdout).ok())
        .flatten()
        .map(|value| value.trim().to_string())
}

fn build_epoch_seconds() -> u64 {
    if let Ok(value) = std::env::var("SOURCE_DATE_EPOCH") {
        return value
            .parse()
            .unwrap_or_else(|_| panic!("SOURCE_DATE_EPOCH invalide : {value:?}"));
    }
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .expect("horloge de build antérieure à 1970")
        .as_secs()
}

fn utc_timestamp(epoch_seconds: u64) -> String {
    let days = (epoch_seconds / 86_400) as i64;
    let seconds = epoch_seconds % 86_400;
    // Conversion jours → date civile (algorithme de Howard Hinnant).
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let day_of_era = z.rem_euclid(146_097);
    let year_of_era =
        (day_of_era - day_of_era / 1_460 + day_of_era / 36_524 - day_of_era / 146_096) / 365;
    let day_of_year = day_of_era - (365 * year_of_era + year_of_era / 4 - year_of_era / 100);
    let shifted_month = (5 * day_of_year + 2) / 153;
    let day = day_of_year - (153 * shifted_month + 2) / 5 + 1;
    let month = if shifted_month < 10 {
        shifted_month + 3
    } else {
        shifted_month - 9
    };
    let year = year_of_era + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        seconds / 3_600,
        seconds % 3_600 / 60,
        seconds % 60
    )
}

fn is_revision(value: &str) -> bool {
    value.len() == 40
        && value
            .bytes()
            .all(|character| matches!(character, b'0'..=b'9' | b'a'..=b'f'))
}

fn is_tree_state(value: &str) -> bool {
    matches!(value, "clean" | "dirty" | "unknown")
}

fn is_utc_timestamp(value: &str) -> bool {
    let bytes = value.as_bytes();
    bytes.len() == 20
        && bytes
            .iter()
            .enumerate()
            .all(|(index, character)| match index {
                4 | 7 => *character == b'-',
                10 => *character == b'T',
                13 | 16 => *character == b':',
                19 => *character == b'Z',
                _ => character.is_ascii_digit(),
            })
}
