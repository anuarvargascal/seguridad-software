import { reactive } from "vue";
import { api } from "./api";

function leerUsuarioGuardado() {
  try {
    return JSON.parse(localStorage.getItem("usuario") || "null");
  } catch {
    return null;
  }
}

export const sesion = reactive({
  usuario: leerUsuarioGuardado(),
  perfil: null,
  saldo_centavos: 0,
  inicializada: false,

  iniciar(usuario) {
    this.usuario = usuario;
    localStorage.setItem("usuario", JSON.stringify(usuario));
  },

  limpiar() {
    this.usuario = null;
    this.perfil = null;
    this.saldo_centavos = 0;
    localStorage.removeItem("usuario");
  },

  async refrescar() {
    try {
      const datos = await api("/auth/yo");
      this.usuario = datos.usuario;
      this.perfil = datos.perfil || null;
      this.saldo_centavos = Number(datos.saldo_centavos || 0);
      localStorage.setItem("usuario", JSON.stringify(datos.usuario));
      this.inicializada = true;
      return this.usuario;
    } catch {
      this.limpiar();
      this.inicializada = true;
      return null;
    }
  },

  async cargarSiHaceFalta() {
    if (this.inicializada) return this.usuario;
    return this.refrescar();
  },

  async salir() {
    await api("/auth/salir", { metodo: "POST" }).catch(() => {});
    this.limpiar();
    this.inicializada = true;
  },

  activa() {
    return this.usuario !== null;
  },
});
