<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const perfil = ref(null);
const usuario = ref(null);
const saldoCentavos = ref(0);
const referidos = ref([]);
const tarjetaUrl = ref("");
const formulario = ref({ nombre: "", fecha_nacimiento: "" });
const meses = ref(1);
const mensaje = ref("");
const error = ref("");

function formatoSaldo(centavos) {
  return `${(Number(centavos || 0) / 100).toFixed(2)} créditos`;
}

async function cargarTarjeta() {
  tarjetaUrl.value = "";
  try {
    const resp = await api("/perfil/tarjeta");
    const blob = await resp.blob();
    tarjetaUrl.value = URL.createObjectURL(blob);
  } catch {
    tarjetaUrl.value = "";
  }
}

async function cargar() {
  error.value = "";
  try {
    const datos = await api("/perfil");
    usuario.value = datos.usuario;
    perfil.value = datos.perfil;
    saldoCentavos.value = Number(datos.saldo_centavos || 0);
    formulario.value.nombre = usuario.value?.nombre || "";
    formulario.value.fecha_nacimiento = (perfil.value?.fecha_nacimiento || "").slice(0, 10);
    referidos.value = (await api("/perfil/referidos")).referidos || [];
    if (usuario.value?.rol === "profesional") await cargarTarjeta();
  } catch (e) {
    error.value = e.message;
  }
}

async function guardar() {
  mensaje.value = "";
  error.value = "";
  if (!formulario.value.nombre.trim() || !formulario.value.fecha_nacimiento) {
    error.value = "Nombre y fecha de nacimiento son obligatorios.";
    return;
  }
  try {
    const r = await api("/perfil", { metodo: "PUT", cuerpo: formulario.value });
    mensaje.value = r.mensaje;
    await sesion.refrescar();
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function reenviarVerificacion() {
  mensaje.value = "";
  error.value = "";
  try {
    const r = await api("/auth/reenviar-verificacion", { metodo: "POST", cuerpo: { email: usuario.value?.email } });
    mensaje.value = r.mensaje;
  } catch (e) {
    error.value = e.message;
  }
}

async function canjear() {  mensaje.value = "";
  error.value = "";
  if (Number(meses.value) <= 0) return (error.value = "Ingrese un número de meses válido.");
  try {
    const r = await api("/perfil/canjear-premium", { metodo: "POST", cuerpo: { meses: Number(meses.value) } });
    mensaje.value = r.mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Mi perfil</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="row g-3" v-if="usuario && perfil">
      <div class="col-lg-7">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Datos personales</h2>
          <form class="row g-3" @submit.prevent="guardar">
            <div class="col-md-6"><label class="form-label" for="perfil-correo">Correo</label><input id="perfil-correo" class="form-control" :value="usuario.email" disabled /></div>
            <div class="col-md-6"><label class="form-label" for="perfil-rol">Rol</label><input id="perfil-rol" class="form-control" :value="usuario.rol" disabled /></div>
            <div class="col-md-6"><label class="form-label" for="perfil-nombre">Nombre</label><input id="perfil-nombre" class="form-control" v-model="formulario.nombre" required /></div>
            <div class="col-md-6"><label class="form-label" for="perfil-fecha-nacimiento">Fecha de nacimiento</label><input id="perfil-fecha-nacimiento" class="form-control" type="date" v-model="formulario.fecha_nacimiento" required /></div>
            <div class="col-12"><button type="submit" class="btn btn-dark">Guardar cambios</button></div>
          </form>
        </div></div>
      </div>
      <div class="col-lg-5">
        <div class="card shadow-sm mb-3"><div class="card-body">
          <h2 class="h6">Beneficios</h2>
          <p class="mb-1"><strong>Saldo:</strong> {{ formatoSaldo(saldoCentavos) }}</p>
          <p class="mb-1"><strong>Puntos:</strong> {{ perfil.puntos }}</p>
          <p class="mb-1" v-if="perfil.puntos_retenidos"><strong>Puntos en retención:</strong> {{ perfil.puntos_retenidos }} (hasta {{ perfil.retencion_hasta }})</p>
          <p class="mb-1"><strong>Correo verificado:</strong> {{ perfil.correo_verificado_en || 'No verificado' }}</p>
          <p class="mb-1"><strong>Código de referido:</strong> {{ perfil.codigo_referido || 'N/A' }}</p>
          <p class="mb-0"><strong>Premium hasta:</strong> {{ perfil.premium_hasta || 'Sin premium activo' }}</p>
          <button type="button" v-if="!perfil.correo_verificado_en" class="btn btn-outline-dark btn-sm mt-2" @click="reenviarVerificacion">Reenviar verificación</button>
        </div></div>
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Canjear puntos por premium</h2>
          <div class="input-group"><label class="visually-hidden" for="canje-meses">Meses de premium</label><input id="canje-meses" type="number" min="1" class="form-control" v-model.number="meses" /><button type="button" class="btn btn-outline-dark" @click="canjear">Canjear</button></div>
        </div></div>
      </div>

      <div class="col-12" v-if="usuario.rol === 'profesional'">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Tarjeta profesional</h2>
          <img v-if="tarjetaUrl" :src="tarjetaUrl" alt="Tarjeta profesional" class="img-fluid border rounded" style="max-height: 320px" />
          <p v-else class="text-secondary mb-0">No hay tarjeta disponible.</p>
        </div></div>
      </div>

      <div class="col-12">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Referidos</h2>
          <div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th>Nombre</th><th>Correo</th><th>Puntos</th><th>Fecha</th></tr></thead><tbody>
            <tr v-for="item in referidos" :key="item.id"><td>{{ item.nombre }}</td><td>{{ item.email }}</td><td>{{ item.puntos_otorgados }}</td><td>{{ item.creado_en }}</td></tr>
            <tr v-if="referidos.length===0"><td colspan="4" class="text-secondary">Aún no tiene referidos.</td></tr>
          </tbody></table></div>
        </div></div>
      </div>
    </div>
  </section>
</template>
