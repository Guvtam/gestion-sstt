/* Guardar una cuenta conserva el desplazamiento; el servidor conserva filtros/página. */
(() => {
    const clave = "sstt.cuentas.ubicacion";
    const tabla = document.querySelector(".cuentas-tabla-contenedor");
    const url = () => {
        const entrada = new URLSearchParams(window.location.search);
        const filtros = new URLSearchParams();
        ["q", "tipo", "pendientes", "estado_ceco", "page"].forEach(campo => {
            const valores = entrada.getAll(campo);
            if (valores.length) filtros.set(campo, valores[valores.length - 1]);
        });
        return window.location.pathname + "?" + filtros.toString();
    };
    document.querySelectorAll("form[data-guardar-cuenta]").forEach(form => {
        form.addEventListener("submit", () => {
            try {
                sessionStorage.setItem(clave, JSON.stringify({url: url(), y: window.scrollY,
                    x: tabla ? tabla.scrollLeft : 0, fecha: Date.now()}));
            } catch (_) { /* El ancla de fila funciona sin almacenamiento. */ }
        });
    });
    window.addEventListener("load", () => {
        try {
            const anterior = JSON.parse(sessionStorage.getItem(clave) || "null");
            sessionStorage.removeItem(clave);
            if (!anterior || anterior.url !== url() || Date.now() - anterior.fecha > 60000) return;
            if (!Number.isFinite(anterior.y) || !Number.isFinite(anterior.x)) return;
            if (tabla) tabla.scrollLeft = Math.max(0, anterior.x);
            window.scrollTo(0, Math.max(0, anterior.y));
        } catch (_) { /* No impedir el uso si el navegador bloquea sessionStorage. */ }
    });
})();
