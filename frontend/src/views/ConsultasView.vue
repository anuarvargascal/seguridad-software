<script setup>
import { onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import { api } from "@/api";
import { sesion } from "@/sesion";

const consultas = ref([]);
const detalle = ref(null);
const consentimiento = ref(false);
const mensaje = ref("");
const error = ref("");

function formatoCosto(centavos) {
  return `${(Number(centavos || 0) / 100).toFixed(2)} créditos`;
}

async function cargar() {
  error.value = "";
  try {
    consultas.value = (await api("/consultas")).consultas || [];
  } catch (e) {
    error.value = e.message;
  }
}

async function verDetalle(id) {
  mensaje.value = "";
  error.value = "";
  try {
    detalle.value = (await api(`/consultas/${id}`)).consulta;
    consentimiento.value = Boolean(detalle.value.consentimiento_metricas);
  } catch (e) {
    error.value = e.message;
  }
}

async function guardarConsentimiento() {
  if (!detalle.value) return;
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/consultas/${detalle.value.id}/consentimiento`, { metodo: "POST", cuerpo: { otorgado: consentimiento.value } })).mensaje;
    await verDetalle(detalle.value.id);
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Consultas</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="row g-3">
      <div class="col-lg-7">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Historial</h2>
          <div class="table-responsive"><table class="table table-sm"><thead><tr><th>ID</th><th>Estado</th><th>Fecha</th><th>Costo</th><th></th></tr></thead><tbody>
            <tr v-for="c in consultas" :key="c.id"><td>{{ c.id }}</td><td>{{ c.estado }}</td><td>{{ c.creado_en }}</td><td>{{ formatoCosto(c.costo_centavos) }}</td><td><button type="button" class="btn btn-outline-dark btn-sm" @click="verDetalle(c.id)">Detalle</button></td></tr>
            <tr v-if="consultas.length===0"><td colspan="5" class="text-secondary">No hay consultas.</td></tr>
          </tbody></table></div>
        </div></div>
      </div>

      <div class="col-lg-5" v-if="detalle">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Detalle #{{ detalle.id }}</h2>
          <p class="mb-1"><strong>Estado:</strong> {{ detalle.estado }}</p>
          <template v-if="sesion.usuario?.rol !== 'admin'">
            <p class="mb-1"><strong>Diagnóstico:</strong> {{ detalle.diagnostico_resumen || 'Sin registrar' }}</p>
            <p class="mb-1"><strong>Notas:</strong> {{ detalle.notas_clinicas || 'Sin registrar' }}</p>
          </template>
          <p class="mb-2"><strong>Costo:</strong> {{ formatoCosto(detalle.costo_centavos) }}</p>

          <div v-if="sesion.usuario?.rol==='paciente'" class="form-check form-switch mb-2">
            <input id="consentimiento" class="form-check-input" type="checkbox" v-model="consentimiento" />
            <label for="consentimiento" class="form-check-label">Autorizar acceso a métricas</label>
          </div>
          <button type="button" v-if="sesion.usuario?.rol==='paciente'" class="btn btn-outline-dark btn-sm mb-2" @click="guardarConsentimiento">Guardar consentimiento</button>

          <RouterLink
            v-if="sesion.usuario?.rol==='profesional'"
            class="btn btn-primary btn-sm"
            :to="{ name: 'atencion', params: { id: detalle.id } }"
          >Abrir atención</RouterLink>
        </div></div>
      </div>
    </div>
  </section>
</template>
