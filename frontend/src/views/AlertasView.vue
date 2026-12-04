<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";
import { useRoute, useRouter } from "vue-router";

const profesionales = ref([]);

const alertas = ref([]);
const eventos = ref([]);
const form = ref({ metrica: "heart-rate", operador: ">", umbral: 0, profesional_id: "" });
const editando = ref(null);
const mensaje = ref("");
const error = ref("");
const operadores = [">", ">=", "<", "<="];
const metricas = ["heart-rate", "step-count", "oxygen-saturation", "sleep-duration"];

const route = useRoute();
const router = useRouter();
const termino = ref(String(route.query.q || ""));


async function cargar() {
  error.value = "";
  try {
    alertas.value = (await api("/alertas")).alertas || [];
    eventos.value = (await api("/alertas/eventos")).eventos || [];
  } catch (e) {
    error.value = e.message;
  }
}

// Obtener profesionales para los select
async function getProfesionales() {
  error.value = "";
  mensaje.value = "";
  router.replace({ query: termino.value.trim() ? { q: termino.value.trim() } : {} });
  try {
    const datos = await api(`/directorio?q=${encodeURIComponent(termino.value.trim())}`);
    profesionales.value = datos.resultados || [];
  } catch (e) {
    error.value = e.message;
  }
}

function nombreProfesional(id) {
  const profesional = profesionales.value.find(p => Number(p.id) === Number(id));
  return profesional ? profesional.nombre : "-";
}

async function crear() {
  mensaje.value = "";
  error.value = "";
  if (Number(form.value.umbral) < 0) return (error.value = "El umbral debe ser un número válido.");
  try {
    const payload = { ...form.value, umbral: Number(form.value.umbral) };
    if (!payload.profesional_id) delete payload.profesional_id;
    mensaje.value = (await api("/alertas", { metodo: "POST", cuerpo: payload })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

// Copia independiente de la alerta para editar. Normaliza profesional_id a ""
// para que el select de edición no comparta estado con el de creación.
function abrirEdicion(alerta) {
  const copia = JSON.parse(JSON.stringify(alerta));
  copia.profesional_id = copia.profesional_id ?? "";
  editando.value = copia;
}

async function guardarEdicion(item) {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/alertas/${item.id}`, { metodo: "PUT", cuerpo: item })).mensaje;
    editando.value = null;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function eliminar(id) {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/alertas/${id}`, { metodo: "DELETE" })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function autorizar(id, profesionalId) {
  mensaje.value = "";
  error.value = "";
  if (!Number(profesionalId)) return (error.value = "Ingrese un ID de profesional válido.");
  try {
    mensaje.value = (await api(`/alertas/${id}/autorizar`, { metodo: "POST", cuerpo: { profesional_id: Number(profesionalId) } })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function revocar(id) {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/alertas/${id}/autorizar`, { metodo: "DELETE" })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

// Inicializar pantalla
onMounted(async () => {
  await Promise.all([
    cargar(),
    getProfesionales()
  ]);
});
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Alertas</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div v-if="sesion.usuario?.rol==='paciente'" class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Crear alerta</h2>
      <form class="row g-2" @submit.prevent="crear">
        <div class="col-md-3"><label class="visually-hidden" for="alerta-metrica">Métrica</label><select id="alerta-metrica" class="form-select" v-model="form.metrica"><option v-for="m in metricas" :key="m" :value="m">{{ m }}</option></select></div>
        <div class="col-md-2"><label class="visually-hidden" for="alerta-operador">Operador</label><select id="alerta-operador" class="form-select" v-model="form.operador"><option v-for="o in operadores" :key="o" :value="o">{{ o }}</option></select></div>
        <div class="col-md-2"><label class="visually-hidden" for="alerta-umbral">Umbral</label><input id="alerta-umbral" type="number" step="0.01" class="form-control" v-model.number="form.umbral" placeholder="Umbral" /></div>
        <div class="col-md-3"><label class="visually-hidden" for="alerta-profesional">Profesional</label><select id="alerta-profesional" class="form-select" v-model="form.profesional_id">
              <option value="">Sin profesional (opcional)</option>
              <option v-for="profesional in profesionales" :key="profesional.id" :value="profesional.id">
                {{ profesional.nombre }}
              </option>
            </select>
        </div>
        <div class="col-md-2"><button type="submit" class="btn btn-dark w-100">Crear</button></div>
      </form>
    </div></div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Listado de alertas</h2>
      <div class="table-responsive"><table class="table table-sm"><thead><tr><th>ID</th><th>Métrica</th><th>Condición</th><th>Activa</th><th>Profesional</th><th>Acciones</th></tr></thead><tbody>
        <tr v-for="a in alertas" :key="a.id">
          <td>{{ a.id }}</td>
          <td>{{ a.metrica }}</td>
          <td>{{ a.operador }} {{ a.umbral }}</td>
          <td>{{ a.activa ? 'Sí' : 'No' }}</td>
          <td><span>{{ nombreProfesional(a.profesional_id) }}</span></td>
          <td class="d-flex gap-1 flex-wrap" v-if="sesion.usuario?.rol==='paciente'">
            <button type="button" class="btn btn-outline-dark btn-sm" @click="abrirEdicion(a)">Editar</button>
            <button type="button" class="btn btn-outline-danger btn-sm" @click="eliminar(a.id)">Eliminar</button>
            <button type="button" class="btn btn-outline-secondary btn-sm" @click="autorizar(a.id, a.profesional_id)">Autorizar</button>
            <button type="button" class="btn btn-outline-secondary btn-sm" @click="revocar(a.id)">Revocar</button>
          </td>
          <td v-else class="text-secondary">Solo lectura</td>
        </tr>
        <tr v-if="alertas.length===0"><td colspan="6" class="text-secondary">No hay alertas.</td></tr>
      </tbody></table></div>
    </div></div>

    <div v-if="editando" class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Editar alerta #{{ editando.id }}</h2>
      <div class="row g-2">
        <div class="col-md-2"><label class="visually-hidden" for="editar-alerta-operador">Operador</label><select id="editar-alerta-operador" class="form-select" v-model="editando.operador"><option v-for="o in operadores" :key="o" :value="o">{{ o }}</option></select></div>
        <div class="col-md-2"><label class="visually-hidden" for="editar-alerta-umbral">Umbral</label><input id="editar-alerta-umbral" type="number" step="0.01" class="form-control" v-model.number="editando.umbral" /></div>
        <div class="col-md-2"><label class="visually-hidden" for="editar-alerta-activa">Estado</label><select id="editar-alerta-activa" class="form-select" v-model.number="editando.activa"><option :value="1">Activa</option><option :value="0">Inactiva</option></select></div>
        <div class="col-md-3"><label class="visually-hidden" for="alerta-profesional-edit">Profesional</label><select id="alerta-profesional-edit" class="form-select" v-model="editando.profesional_id">
              <option value="">Sin profesional (opcional)</option>
              <option v-for="profesional in profesionales" :key="profesional.id" :value="profesional.id">
                {{ profesional.nombre }}
              </option>
            </select>
        </div>
        <div class="col-md-3 d-flex gap-2"><button type="button" class="btn btn-dark btn-sm" @click="guardarEdicion(editando)">Guardar</button><button type="button" class="btn btn-outline-secondary btn-sm" @click="editando=null">Cancelar</button></div>
      </div>
    </div></div>

    <div class="card shadow-sm"><div class="card-body">
      <h2 class="h6">Eventos disparados</h2>
      <div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th>Alerta</th><th>Valor</th><th>Condición</th><th>Fecha</th></tr></thead><tbody>
        <tr v-for="e in eventos" :key="e.id"><td>#{{ e.alerta_id }}</td><td>{{ e.valor }}</td><td>{{ e.operador }} {{ e.umbral }}</td><td>{{ e.creado_en }}</td></tr>
        <tr v-if="eventos.length===0"><td colspan="4" class="text-secondary">No hay eventos.</td></tr>
      </tbody></table></div>
    </div></div>
  </section>
</template>
