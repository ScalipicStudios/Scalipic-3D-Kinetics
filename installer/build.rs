fn main() {
    // The program to install, built before this one.
    println!("cargo:rerun-if-env-changed=KINETICS_APP");
    if let Ok(app) = std::env::var("KINETICS_APP") {
        println!("cargo:rerun-if-changed={app}");
    }
    tauri_build::build();
}
