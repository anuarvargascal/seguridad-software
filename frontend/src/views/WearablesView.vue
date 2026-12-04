<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const dispositivos = ref([]);
const metricas = ref([]);
const resumen = ref({ ultima_lectura: [], promedio_7_dias: [] });
const mensaje = ref("");
const error = ref("");
const dias = ref(1);
const formulario = ref({ nombre: "", fabricante: "", modelo: "", identificador: "" });

async function cargar() {
  error.value = "";
  try {
    dispositivos.value = (await api("/dispositivos")).dispositivos || [];
    metricas.value = (await api("/metricas?limite=50")).metricas || [];
    resumen.value = await api("/metricas/resumen");
  } catch (e) {
    error.value = e.message;
  }
}

async function vincular() {
  mensaje.value = "";
  error.value = "";
  for (const c of ["nombre", "fabricante", "modelo", "identificador"]) {
    if (!formulario.value[c].trim()) return (error.value = `El campo ${c} es obligatorio.`);
  }
  try {
    mensaje.value = (await api("/dispositivos", { metodo: "POST", cuerpo: formulario.value })).mensaje;
    formulario.value = { nombre: "", fabricante: "", modelo: "", identificador: "" };
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function desvincular(id) {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/dispositivos/${id}`, { metodo: "DELETE" })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function importar(id) {
  mensaje.value = "";
  error.value = "";
  if (Number(dias.value) <= 0) return (error.value = "Los días deben ser mayores que cero.");
  try {
    const r = await api(`/dispositivos/${id}/importar`, { metodo: "POST", cuerpo: { dias: Number(dias.value) } });
    mensaje.value = `Importadas: ${r.importadas}, duplicadas: ${r.duplicadas}`;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Wearables</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Vincular dispositivo</h2>
      <form class="row g-2" @submit.prevent="vincular">
        <div class="col-md-3"><label class="visually-hidden" for="wearable-nombre">Nombre</label><input id="wearable-nombre" class="form-control" placeholder="Nombre" v-model="formulario.nombre" /></div>
        <div class="col-md-3"><label class="visually-hidden" for="wearable-fabricante">Fabricante</label><input id="wearable-fabricante" class="form-control" placeholder="Fabricante" v-model="formulario.fabricante" /></div>
        <div class="col-md-2"><label class="visually-hidden" for="wearable-modelo">Modelo</label><input id="wearable-modelo" class="form-control" placeholder="Modelo" v-model="formulario.modelo" /></div>
        <div class="col-md-2"><label class="visually-hidden" for="wearable-identificador">Identificador</label><input id="wearable-identificador" class="form-control" placeholder="Identificador" v-model="formulario.identificador" /></div>
        <div class="col-md-2"><button type="submit" class="btn btn-dark w-100">Vincular</button></div>
      </form>
    </div></div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Dispositivos</h2>
      <div class="mb-2" style="max-width: 220px">
        <label class="form-label" for="importar-dias">Días a importar</label>
        <input id="importar-dias" type="number" min="1" class="form-control form-control-sm" v-model.number="dias" />
      </div>
      <div class="table-responsive"><table class="table table-sm"><thead><tr><th>Nombre</th><th>Estado</th><th>ID</th><th>Importar</th><th>Acción</th></tr></thead><tbody>
        <tr v-for="d in dispositivos" :key="d.id">
          <td>{{ d.nombre }} ({{ d.fabricante }} {{ d.modelo }})</td><td>{{ d.estado }}</td><td>{{ d.identificador }}</td>
          <td><button type="button" class="btn btn-outline-dark btn-sm" @click="importar(d.id)">Importar</button></td>
          <td><button type="button" class="btn btn-outline-danger btn-sm" @click="desvincular(d.id)">Desvincular</button></td>
        </tr>
        <tr v-if="dispositivos.length===0"><td colspan="5" class="text-secondary">No hay dispositivos.</td></tr>
      </tbody></table></div>
    </div></div>

    <div class="row g-3">
      <div class="col-lg-6"><div class="card shadow-sm"><div class="card-body"><h2 class="h6">Resumen por tipo</h2><pre class="small mb-0">{{ JSON.stringify(resumen, null, 2) }}</pre></div></div></div>
      <div class="col-lg-6"><div class="card shadow-sm"><div class="card-body"><h2 class="h6">Últimas métricas</h2><div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th>Tipo</th><th>Valor</th><th>Unidad</th><th>Fecha</th></tr></thead><tbody><tr v-for="m in metricas" :key="m.id"><td>{{ m.tipo }}</td><td>{{ m.valor }}</td><td>{{ m.unidad }}</td><td>{{ m.medida_en }}</td></tr><tr v-if="metricas.length===0"><td colspan="4" class="text-secondary">Sin métricas.</td></tr></tbody></table></div></div></div></div>
    </div>
  </section>
</template>
