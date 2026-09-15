"""Extract production Rust response structs and test one valid failure envelope.

Run with .venv/bin/python docs/audits/2026-09-13/repro_rust_envelope.py.
The temporary Cargo crate uses already cached dependencies, offline.
This isolates deserialization, not the entire native UI transport.
"""

from pathlib import Path
import re
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[3]
source = (repo / "app/src-tauri/src/upscale.rs").read_text()
names = ["MachineEnvelope<T>", "MachineError", "BatchRunResult", "BatchDeliverySpec"]
definitions = []
for name in names:
    match = re.search(r"#\[derive\(Debug, Deserialize\)\]\nstruct " + re.escape(name) + r" \{.*?^\}", source, re.M | re.S)
    assert match is not None, f"Production struct moved: {name}"
    definitions.append(match.group(0))
with tempfile.TemporaryDirectory(prefix="raster-rust-envelope-audit-") as temporary:
    root = Path(temporary)
    (root / "src").mkdir()
    (root / "Cargo.toml").write_text('''[package]
name = "raster-audit-envelope"
version = "0.0.0"
edition = "2021"
[dependencies]
serde = { version = "=1.0.229", features = ["derive"] }
serde_json = "=1.0.151"
''')
    test = '''
#[test]
fn accepts_a_valid_failed_preflight_before_decoding_success_fields() {
    let payload = r#"{"status":"failed","result":{"dry_run":false,"plan":{}},"error":{"code":"preflight.failed","message":"Preflight checks failed","details":{},"retryable":false}}"#;
    let parsed = serde_json::from_str::<MachineEnvelope<BatchRunResult>>(payload);
    assert!(parsed.is_ok(), "A valid failure must reach its structured error: {parsed:?}");
}
'''
    (root / "src/lib.rs").write_text('#![allow(dead_code)]\nuse serde::Deserialize;\n' + '\n'.join(definitions) + test)
    completed = subprocess.run(["cargo", "test", "--offline", "--manifest-path", str(root / "Cargo.toml"), "--", "--nocapture"], cwd=root, timeout=60)
    raise SystemExit(completed.returncode)
