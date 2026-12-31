use std::{fs, path::Path};

/// L'interface embarquée dans l'app : celle de l'exemple, telle quelle, et à côté les pages d'ici, qui chargent le pont de Tauri.
/// Les adresses y sont les mêmes que dans exemple/, d'où Düppel sert l'interface.
fn main() {
    let _ = fs::remove_dir_all("dist");
    for (de, vers) in [("../interface", "dist/interface"), ("interface", "dist/tauri/interface")] {
        println!("cargo:rerun-if-changed={de}");
        fs::create_dir_all(vers).unwrap();
        for f in fs::read_dir(de).unwrap().map(|f| f.unwrap().path()) {
            println!("cargo:rerun-if-changed={}", f.display());
            fs::copy(&f, Path::new(vers).join(f.file_name().unwrap())).unwrap();
        }
    }
    tauri_build::build()
}
