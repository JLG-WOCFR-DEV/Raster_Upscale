use std::fs::File;
use std::io::{Read, Seek, SeekFrom};
use std::path::Path;

const PNG_SIGNATURE: &[u8] = b"\x89PNG\r\n\x1a\n";
const MAX_IFD_ENTRIES: u64 = 256;
// R16-09b : le cœur Python (Pillow 12.3) n'identifie aucun BigTIFF big-endian.
// Même signature et même message que `raster_upscale.image.io`.
const BIGTIFF_BIG_ENDIAN_SIGNATURE: &[u8; 4] = b"MM\x00\x2b";
pub const UNSUPPORTED_TIFF_VARIANT_CODE: &str = "input.unsupported-tiff-variant";

/// Refuse une source que la chaîne de traitement ne sait pas inspecter, avant
/// tout aperçu, ajout à la file ou lancement.
pub fn refuse_unsupported_variant(path: &Path) -> Result<(), String> {
    let mut signature = [0u8; 4];
    let read = File::open(path).and_then(|mut file| file.read_exact(&mut signature));
    if read.is_err() || &signature != BIGTIFF_BIG_ENDIAN_SIGNATURE {
        return Ok(());
    }
    let name = path
        .file_name()
        .map(|name| name.to_string_lossy())
        .unwrap_or_default();
    Err(refuse_unsupported_variant_message(&name))
}

pub fn refuse_unsupported_variant_message(file_name: &str) -> String {
    format!(
        "{UNSUPPORTED_TIFF_VARIANT_CODE} : BigTIFF big-endian (ordre des octets Motorola) \
         non pris en charge : {file_name}. Réenregistrez l’image en TIFF classique ou en \
         BigTIFF little-endian, puis réessayez."
    )
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SourcePrecision {
    pub width: Option<u32>,
    pub height: Option<u32>,
    pub bit_depth: u8,
    pub mode: &'static str,
    pub native16_admissible: bool,
    pub native16_unavailable_reason: Option<&'static str>,
}

impl SourcePrecision {
    fn from_samples(width: u32, height: u32, bit_depth: u8, mode: &'static str) -> Self {
        let (native16_admissible, native16_unavailable_reason) = if bit_depth == 16 {
            if matches!(mode, "RGB" | "RGBA") {
                (true, None)
            } else {
                (false, Some("Lanczos native16 n’admet que RGB ou RGBA."))
            }
        } else {
            (false, None)
        };
        Self {
            width: Some(width),
            height: Some(height),
            bit_depth,
            mode,
            native16_admissible,
            native16_unavailable_reason,
        }
    }
}

pub fn inspect_source_precision(path: &Path, extension: &str) -> Result<SourcePrecision, String> {
    match extension {
        "png" => inspect_png(path),
        "tif" | "tiff" => inspect_tiff(path),
        "jpg" | "jpeg" | "webp" | "bmp" => Ok(SourcePrecision {
            width: None,
            height: None,
            bit_depth: 8,
            mode: "unknown",
            native16_admissible: false,
            native16_unavailable_reason: None,
        }),
        other => Err(format!(
            "format .{other} non pris en charge pour la profondeur native"
        )),
    }
}

fn inspect_png(path: &Path) -> Result<SourcePrecision, String> {
    let mut file = File::open(path).map_err(|error| format!("image inaccessible : {error}"))?;
    let mut header = [0u8; 33];
    file.read_exact(&mut header)
        .map_err(|_| "en-tête PNG illisible".to_string())?;
    if &header[..8] != PNG_SIGNATURE || &header[12..16] != b"IHDR" {
        return Err("signature PNG invalide".into());
    }
    let width = u32::from_be_bytes(header[16..20].try_into().unwrap());
    let height = u32::from_be_bytes(header[20..24].try_into().unwrap());
    let bit_depth = header[24];
    let color_type = header[25];
    if width == 0 || height == 0 {
        return Err("géométrie PNG invalide".into());
    }
    let mode = match color_type {
        0 => "L",
        2 => "RGB",
        4 => "LA",
        6 => "RGBA",
        3 => "P",
        _ => return Err("type de couleur PNG non pris en charge".into()),
    };
    if bit_depth == 0 || bit_depth > 16 {
        return Err("profondeur PNG non prise en charge".into());
    }
    Ok(SourcePrecision::from_samples(
        width, height, bit_depth, mode,
    ))
}

fn inspect_tiff(path: &Path) -> Result<SourcePrecision, String> {
    let mut file = File::open(path).map_err(|error| format!("image inaccessible : {error}"))?;
    let mut header = [0u8; 16];
    file.read_exact(&mut header)
        .map_err(|_| "en-tête TIFF illisible".to_string())?;
    let little = match &header[..2] {
        b"II" => true,
        b"MM" => false,
        _ => return Err("signature TIFF invalide".into()),
    };
    let magic = read_u16(&header, 2, little);
    let (big_tiff, ifd_offset) = match magic {
        42 => (false, u64::from(read_u32(&header, 4, little))),
        43 => {
            if read_u16(&header, 4, little) != 8 || read_u16(&header, 6, little) != 0 {
                return Err("BigTIFF offset size invalide".into());
            }
            (true, read_u64(&header, 8, little))
        }
        _ => return Err("magic TIFF invalide".into()),
    };
    file.seek(SeekFrom::Start(ifd_offset))
        .map_err(|_| "IFD TIFF inaccessible".to_string())?;
    let mut count_buf = [0u8; 8];
    let entry_count = if big_tiff {
        file.read_exact(&mut count_buf)
            .map_err(|_| "IFD TIFF illisible".to_string())?;
        read_u64(&count_buf, 0, little)
    } else {
        file.read_exact(&mut count_buf[..2])
            .map_err(|_| "IFD TIFF illisible".to_string())?;
        u64::from(read_u16(&count_buf, 0, little))
    };
    if entry_count == 0 || entry_count > MAX_IFD_ENTRIES {
        return Err("IFD TIFF hors contrat".into());
    }
    let entry_size = if big_tiff { 20usize } else { 12usize };
    let mut entries = vec![0u8; entry_count as usize * entry_size];
    file.read_exact(&mut entries)
        .map_err(|_| "entrées TIFF illisibles".to_string())?;

    let mut width = None;
    let mut height = None;
    let mut bits = None;
    let mut samples = None;
    let mut photometric = None;
    let mut extra = None;
    for index in 0..entry_count as usize {
        let entry = &entries[index * entry_size..(index + 1) * entry_size];
        let tag = read_u16(entry, 0, little);
        let field_type = read_u16(entry, 2, little);
        let count = if big_tiff {
            read_u64(entry, 4, little)
        } else {
            u64::from(read_u32(entry, 4, little))
        };
        let value_offset = if big_tiff { 12 } else { 8 };
        let inline = if big_tiff {
            read_u64(entry, value_offset, little)
        } else {
            u64::from(read_u32(entry, value_offset, little))
        };
        match tag {
            256 => width = Some(tiff_scalar(field_type, count, inline, little)?),
            257 => height = Some(tiff_scalar(field_type, count, inline, little)?),
            258 => {
                bits = Some(tiff_bits_per_sample(
                    &mut file, field_type, count, inline, little,
                )?)
            }
            277 => samples = Some(tiff_scalar(field_type, count, inline, little)? as u16),
            262 => photometric = Some(tiff_scalar(field_type, count, inline, little)?),
            338 => extra = Some(count),
            _ => {}
        }
    }
    let width = width.ok_or("largeur TIFF absente")?;
    let height = height.ok_or("hauteur TIFF absente")?;
    if width == 0 || height == 0 {
        return Err("géométrie TIFF invalide".into());
    }
    let bit_depth = bits.ok_or("profondeur TIFF absente")?;
    if bit_depth == 0 || bit_depth > 16 {
        return Err("profondeur TIFF non prise en charge".into());
    }
    let sample_count = samples.unwrap_or(1);
    let mode = match (photometric.unwrap_or(1), sample_count, extra.unwrap_or(0)) {
        (2, 4, 1) => "RGBA",
        (2, 3, 0) => "RGB",
        (1, 2, 1) => "LA",
        (1, 1, 0) => "L",
        _ => "unknown",
    };
    Ok(SourcePrecision::from_samples(
        width, height, bit_depth, mode,
    ))
}

fn tiff_scalar(field_type: u16, count: u64, inline: u64, little: bool) -> Result<u32, String> {
    if count != 1 {
        return Err("étiquette TIFF scalaire invalide".into());
    }
    match field_type {
        3 => Ok(u32::from(if little {
            (inline & 0xffff) as u16
        } else {
            ((inline >> 16) & 0xffff) as u16
        })),
        4 => Ok(if little {
            (inline & 0xffff_ffff) as u32
        } else {
            inline as u32
        }),
        _ => Err("type TIFF non pris en charge".into()),
    }
}

fn tiff_bits_per_sample(
    file: &mut File,
    field_type: u16,
    count: u64,
    inline: u64,
    little: bool,
) -> Result<u8, String> {
    if field_type != 3 || count == 0 || count > 4 {
        return Err("BitsPerSample TIFF invalide".into());
    }
    if count == 1 {
        return u8::try_from(tiff_scalar(field_type, count, inline, little)?)
            .map_err(|_| "profondeur TIFF hors contrat".into());
    }
    file.seek(SeekFrom::Start(inline))
        .map_err(|_| "BitsPerSample TIFF inaccessible".to_string())?;
    let mut buf = vec![0u8; (count as usize) * 2];
    file.read_exact(&mut buf)
        .map_err(|_| "BitsPerSample TIFF illisible".to_string())?;
    let values: Vec<u16> = (0..count as usize)
        .map(|index| read_u16(&buf, index * 2, little))
        .collect();
    if values.iter().any(|value| *value != values[0]) {
        return Err("BitsPerSample TIFF inconsistants".into());
    }
    u8::try_from(values[0]).map_err(|_| "profondeur TIFF hors contrat".into())
}

fn read_u16(buffer: &[u8], offset: usize, little: bool) -> u16 {
    let bytes = [buffer[offset], buffer[offset + 1]];
    if little {
        u16::from_le_bytes(bytes)
    } else {
        u16::from_be_bytes(bytes)
    }
}

fn read_u32(buffer: &[u8], offset: usize, little: bool) -> u32 {
    let bytes = [
        buffer[offset],
        buffer[offset + 1],
        buffer[offset + 2],
        buffer[offset + 3],
    ];
    if little {
        u32::from_le_bytes(bytes)
    } else {
        u32::from_be_bytes(bytes)
    }
}

fn read_u64(buffer: &[u8], offset: usize, little: bool) -> u64 {
    let bytes = buffer[offset..offset + 8].try_into().unwrap();
    if little {
        u64::from_le_bytes(bytes)
    } else {
        u64::from_be_bytes(bytes)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn refuses_only_big_endian_bigtiff_with_the_core_message() {
        let dir = std::env::temp_dir().join(format!("raster-tiff-variant-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let headers: [(&str, &[u8]); 5] = [
            ("b16-be-big.tif", b"MM\x00\x2b\x00\x08\x00\x00"),
            ("b16-le-big.tif", b"II\x2b\x00\x08\x00\x00\x00"),
            ("b16-be-classic.tif", b"MM\x00\x2a\x00\x00\x00\x08"),
            ("b16-le-classic.tif", b"II\x2a\x00\x08\x00\x00\x00"),
            ("short.tif", b"MM"),
        ];
        for (name, header) in headers {
            File::create(dir.join(name))
                .unwrap()
                .write_all(header)
                .unwrap();
        }

        // Same literal as tests/test_unsupported_tiff_variant.py.
        assert_eq!(
            refuse_unsupported_variant(&dir.join("b16-be-big.tif")).unwrap_err(),
            "input.unsupported-tiff-variant : BigTIFF big-endian (ordre des octets Motorola) \
             non pris en charge : b16-be-big.tif. Réenregistrez l’image en TIFF classique ou \
             en BigTIFF little-endian, puis réessayez."
        );
        for name in [
            "b16-le-big.tif",
            "b16-be-classic.tif",
            "b16-le-classic.tif",
            "short.tif",
        ] {
            assert!(
                refuse_unsupported_variant(&dir.join(name)).is_ok(),
                "{name}"
            );
        }
        assert!(refuse_unsupported_variant(&dir.join("missing.tif")).is_ok());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn png_ihdr_reports_sixteen_bit_rgb() {
        let mut data = PNG_SIGNATURE.to_vec();
        data.extend_from_slice(&13u32.to_be_bytes());
        data.extend_from_slice(b"IHDR");
        data.extend_from_slice(&8u32.to_be_bytes());
        data.extend_from_slice(&6u32.to_be_bytes());
        data.extend_from_slice(&[16, 2, 0, 0, 0]);
        data.extend_from_slice(&[0, 0, 0, 0]);
        let dir = std::env::temp_dir().join(format!("raster-png-header-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("ihdr.png");
        File::create(&path).unwrap().write_all(&data).unwrap();
        let precision = inspect_png(&path).unwrap();
        assert_eq!(precision.width, Some(8));
        assert_eq!(precision.height, Some(6));
        assert_eq!(precision.bit_depth, 16);
        assert_eq!(precision.mode, "RGB");
        assert!(precision.native16_admissible);
        let _ = std::fs::remove_file(&path);
        let _ = std::fs::remove_dir(&dir);
    }

    #[test]
    fn classic_tiff_reports_sixteen_bit_rgb_from_offset_bits_per_sample() {
        let mut data = Vec::new();
        data.extend_from_slice(b"II");
        data.extend_from_slice(&42u16.to_le_bytes());
        data.extend_from_slice(&8u32.to_le_bytes());
        data.extend_from_slice(&8u16.to_le_bytes());
        let bits_offset = 8u32 + 2 + 8 * 12 + 4;
        let strip_offset = bits_offset + 6;
        let entry = |tag: u16, field_type: u16, count: u32, value: u32| {
            let mut bytes = Vec::new();
            bytes.extend_from_slice(&tag.to_le_bytes());
            bytes.extend_from_slice(&field_type.to_le_bytes());
            bytes.extend_from_slice(&count.to_le_bytes());
            bytes.extend_from_slice(&value.to_le_bytes());
            bytes
        };
        data.extend_from_slice(&entry(256, 3, 1, 2));
        data.extend_from_slice(&entry(257, 3, 1, 2));
        data.extend_from_slice(&entry(258, 3, 3, bits_offset));
        data.extend_from_slice(&entry(262, 3, 1, 2));
        data.extend_from_slice(&entry(273, 4, 1, strip_offset));
        data.extend_from_slice(&entry(277, 3, 1, 3));
        data.extend_from_slice(&entry(278, 3, 1, 2));
        data.extend_from_slice(&entry(279, 4, 1, 24));
        data.extend_from_slice(&0u32.to_le_bytes());
        data.extend_from_slice(&16u16.to_le_bytes());
        data.extend_from_slice(&16u16.to_le_bytes());
        data.extend_from_slice(&16u16.to_le_bytes());
        data.extend_from_slice(&[0u8; 24]);
        let dir = std::env::temp_dir().join(format!("raster-tiff-header-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("rgb16.tif");
        File::create(&path).unwrap().write_all(&data).unwrap();
        let precision = inspect_tiff(&path).unwrap();
        assert_eq!(precision.width, Some(2));
        assert_eq!(precision.height, Some(2));
        assert_eq!(precision.bit_depth, 16);
        assert_eq!(precision.mode, "RGB");
        assert!(precision.native16_admissible);
        let _ = std::fs::remove_file(&path);
        let _ = std::fs::remove_dir(&dir);
    }
}
