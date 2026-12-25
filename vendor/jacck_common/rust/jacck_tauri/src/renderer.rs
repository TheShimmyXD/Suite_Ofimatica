//! Como compone WebKitGTK la ventana en Linux.

/// Variable de WebKitGTK que apaga su renderizador DMABUF.
const VARIABLE: &str = "WEBKIT_DISABLE_DMABUF_RENDERER";
/// Existe si esta cargado el controlador propietario de NVIDIA.
const NVIDIA_DRIVER: &str = "/proc/driver/nvidia/version";

/// Con el controlador de NVIDIA, WebKitGTK va a menos de la mitad de los cuadros si usa DMABUF:
/// 39 ms por cuadro contra 16 (Suite_Ofimatica, 2026-12-22, WebKitGTK 2.52.6 y GTX 1660 SUPER).
/// Con otras tarjetas no se ha medido y se deja como viene. Se llama antes de crear hilos.
pub fn avoid_slow_dmabuf() {
    let nvidia = std::path::Path::new(NVIDIA_DRIVER).exists();
    if should_disable(nvidia, std::env::var_os(VARIABLE).is_some()) {
        std::env::set_var(VARIABLE, "1");
    }
}

/// Si el usuario ya puso la variable, con el valor que sea, manda la suya.
fn should_disable(nvidia: bool, already_set: bool) -> bool {
    nvidia && !already_set
}

#[cfg(test)]
mod tests {
    use super::should_disable;

    #[test]
    fn only_with_nvidia_and_without_a_choice_of_the_user() {
        assert!(should_disable(true, false));
        assert!(!should_disable(true, true));
        assert!(!should_disable(false, false));
        assert!(!should_disable(false, true));
    }
}
