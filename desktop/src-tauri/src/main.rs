//! Ventana de escritorio de Suite Ofimatica: todo lo de Tauri vive en el crate comun
//! `jacck_tauri`; aqui solo van el prefijo, como se lanza la API y el tamano al abrir.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

/// El mismo de `entrypoints/api/run.py`.
const PREFIX: &str = "SUITE";
/// Fraccion del area libre del monitor al abrir.
const SCREEN_FRACTION: (f64, f64) = (0.8, 0.85);

/// Con NVIDIA, WebKitGTK compone la ventana a menos de la mitad de los cuadros si usa DMABUF
/// (medido en bench/resultados/2026-12-22_desplazamiento.md). Quien ponga la variable, manda.
#[cfg(target_os = "linux")]
fn avoid_slow_renderer() {
    const VARIABLE: &str = "WEBKIT_DISABLE_DMABUF_RENDERER";
    let nvidia = std::path::Path::new("/proc/driver/nvidia/version").exists();
    if nvidia && std::env::var_os(VARIABLE).is_none() {
        std::env::set_var(VARIABLE, "1");
    }
}

fn main() {
    // Antes que nada: despues de arrancar hay otros hilos y WebKit ya la leyo.
    #[cfg(target_os = "linux")]
    avoid_slow_renderer();
    let root = jacck_tauri::project_root(PREFIX, env!("CARGO_MANIFEST_DIR"));
    let mut spec =
        jacck_tauri::SidecarSpec::python(PREFIX, &root, &["main.py", "api"], "logs/suite.log");
    // El libro con que se lanzo la ventana, si lo hay: lo abre la API.
    spec.args.extend(std::env::args_os().skip(1).take(1));
    jacck_tauri::run(
        spec,
        SCREEN_FRACTION,
        tauri::generate_context!(),
        |builder| builder.plugin(tauri_plugin_dialog::init()),
    );
}
