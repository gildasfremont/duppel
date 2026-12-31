use std::{fs, path::Path};

/// The interface bundled into the app: the example's own, as it is, and next to it the pages from here, which load the Tauri bridge.
/// The addresses are the same as in example/, from where Düppel serves the interface.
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
