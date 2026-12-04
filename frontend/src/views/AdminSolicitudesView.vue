<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const estado = ref("pendiente");
const solicitudes = ref([]);
const resumen = ref(null);
const motivo = ref("");
const objetivoRechazo = ref(null);
const tarjetaUrl = ref("");
const mensaje = ref("");
const error = ref("");

async function cargar() {
  error.value = "";
  try {
    solicitudes.value = (await api(`/admin/solicitudes?estado=${estado.value}`)).solicitudes || [];
    resumen.value = (await api("/admin/resumen")).resumen || null;
  } catch (e) {
    error.value = e.message;
  }
}

async function verTarjeta(id) {
  error.value = "";
  try {
    const resp = await api(`/admin/solicitudes/${id}/tarjeta`);
    const blob = await resp.blob();
    tarjetaUrl.value = URL.createObjectURL(blob);
  } catch (e) {
    error.value = e.message;
  }
}

async function aprobar(id) {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/admin/solicitudes/${id}/aprobar`, { metodo: "POST" })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function rechazar() {
  if (!objetivoRechazo.value) return;
  if (!motivo.value.trim()) return (error.value = "Debe ingresar el motivo de rechazo.");
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/admin/solicitudes/${objetivoRechazo.value}/rechazar`, { metodo: "POST", cuerpo: { motivo: motivo.value } })).mensaje;
    objetivoRechazo.value = null;
    motivo.value = "";
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Solicitudes de profesionales</h1>
    <div class="d-flex flex-wrap gap-2 mb-3">
      <label class="visually-hidden" for="filtro-estado">Filtrar por estado</label>
      <select id="filtro-estado" class="form-select" style="max-width: 220px" v-model="estado" @change="cargar">
        <option value="pendiente">Pendientes</option><option value="aprobada">Aprobadas</option><option value="rechazada">Rechazadas</option><option value="todas">Todas</option>
      </select>
      <button type="button" class="btn btn-outline-dark" @click="cargar">Actualizar</button>
    </div>
    <div v-if="resumen" class="small text-secondary mb-2">Pendientes: {{ resumen.pendientes }} · Aprobadas: {{ resumen.aprobadas }} · Rechazadas: {{ resumen.rechazadas }}</div>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="table-responsive">
      <table class="table table-sm align-middle">
        <thead><tr><th>ID</th><th>Nombre</th><th>Correo</th><th>Estado</th><th>Motivo</th><th>Acciones</th></tr></thead>
        <tbody>
          <tr v-for="s in solicitudes" :key="s.id">
            <td>{{ s.id }}</td><td>{{ s.nombre }}</td><td>{{ s.email }}</td><td>{{ s.estado }}</td><td>{{ s.motivo || '-' }}</td>
            <td class="d-flex flex-wrap gap-1">
              <button type="button" class="btn btn-outline-secondary btn-sm" @click="verTarjeta(s.id)">Tarjeta</button>
              <button type="button" class="btn btn-success btn-sm" @click="aprobar(s.id)">Aprobar</button>
              <button type="button" class="btn btn-danger btn-sm" @click="objetivoRechazo=s.id">Rechazar</button>
            </td>
          </tr>
          <tr v-if="solicitudes.length===0"><td colspan="6" class="text-secondary">Sin solicitudes para el filtro actual.</td></tr>
        </tbody>
      </table>
    </div>

    <div v-if="objetivoRechazo" class="card shadow-sm mt-3"><div class="card-body">
      <h2 class="h6">Rechazar solicitud #{{ objetivoRechazo }}</h2>
      <label class="visually-hidden" for="motivo-rechazo">Motivo del rechazo</label>
      <textarea id="motivo-rechazo" class="form-control mb-2" rows="2" v-model="motivo" placeholder="Motivo del rechazo"></textarea>
      <div class="d-flex gap-2"><button type="button" class="btn btn-danger btn-sm" @click="rechazar">Confirmar rechazo</button><button type="button" class="btn btn-outline-secondary btn-sm" @click="objetivoRechazo=null">Cancelar</button></div>
    </div></div>

    <div v-if="tarjetaUrl" class="card shadow-sm mt-3"><div class="card-body">
      <h2 class="h6">Tarjeta profesional</h2>
      <img :src="tarjetaUrl" alt="Tarjeta profesional" class="img-fluid border rounded" style="max-height:420px" />
    </div></div>
  </section>
</template>
