import { createRouter, createWebHistory } from "vue-router";
import { sesion } from "@/sesion";
import InicioView from "@/views/InicioView.vue";
import IngresarView from "@/views/IngresarView.vue";
import RegistroView from "@/views/RegistroView.vue";
import DirectorioView from "@/views/DirectorioView.vue";
import PanelView from "@/views/PanelView.vue";
import PerfilView from "@/views/PerfilView.vue";
import AdminSolicitudesView from "@/views/AdminSolicitudesView.vue";
import WearablesView from "@/views/WearablesView.vue";
import DisponibilidadView from "@/views/DisponibilidadView.vue";
import ConsultasView from "@/views/ConsultasView.vue";
import AtencionView from "@/views/AtencionView.vue";
import AlertasView from "@/views/AlertasView.vue";
import CreditosView from "@/views/CreditosView.vue";
import VerificarCorreoView from "@/views/VerificarCorreoView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "inicio", component: InicioView },
    { path: "/ingresar", name: "ingresar", component: IngresarView },
    { path: "/registro", name: "registro", component: RegistroView },
    { path: "/directorio", name: "directorio", component: DirectorioView,meta: { requiereSesion: true } },
    { path: "/panel", name: "panel", component: PanelView, meta: { requiereSesion: true } },
    { path: "/perfil", name: "perfil", component: PerfilView, meta: { requiereSesion: true } },
    {
      path: "/admin/solicitudes",
      name: "admin-solicitudes",
      component: AdminSolicitudesView,
      meta: { requiereSesion: true, roles: ["admin"] },
    },
    {
      path: "/wearables",
      name: "wearables",
      component: WearablesView,
      meta: { requiereSesion: true, roles: ["paciente"] },
    },
    {
      path: "/disponibilidad",
      name: "disponibilidad",
      component: DisponibilidadView,
      meta: { requiereSesion: true, roles: ["profesional"] },
    },
    { path: "/consultas", name: "consultas", component: ConsultasView, meta: { requiereSesion: true } },
    {
      path: "/atencion/:id",
      name: "atencion",
      component: AtencionView,
      meta: { requiereSesion: true, roles: ["profesional"] },
    },
    {
      path: "/alertas",
      name: "alertas",
      component: AlertasView,
      meta: { requiereSesion: true, roles: ["paciente", "profesional"] },
    },
    { path: "/creditos", name: "creditos", component: CreditosView, meta: { requiereSesion: true } },
    { path: "/verificar-correo", name: "verificar-correo", component: VerificarCorreoView },
  ],
});

router.beforeEach(async (destino) => {
  if (!destino.meta.requiereSesion) return true;

  await sesion.cargarSiHaceFalta();

  if (!sesion.activa()) {
    return { name: "ingresar", query: { redirigir: destino.fullPath } };
  }

  if (destino.meta.roles && !destino.meta.roles.includes(sesion.usuario.rol)) {
    return { name: "panel" };
  }

  return true;
});

export default router;
