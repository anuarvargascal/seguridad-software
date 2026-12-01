// Cliente API para HealthSync.

export class ErrorApi extends Error {
  constructor(mensaje, estado, detalle = null) {
    super(mensaje);
    this.estado = estado;
    this.detalle = detalle;
  }
}

function extraerMensajeError(datos, estado) {
  if (typeof datos?.error === "string" && datos.error.trim()) return datos.error;
  if (typeof datos?.mensaje === "string" && datos.mensaje.trim()) return datos.mensaje;
  return `Error ${estado}`;
}


export async function api(ruta, { metodo = "GET", cuerpo, headers = {} } = {}) {
  const opciones = {
    method: metodo,
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...headers,
    },
  };

  if (metodo !== "GET") {
    if (cuerpo instanceof FormData) {
      opciones.body = cuerpo;
    } else {
      opciones.headers["Content-Type"] = "application/json";
      opciones.body = JSON.stringify(cuerpo ?? {});
    }
  }

  const url = `/api${ruta}`;


  try {
    const respuesta = await fetch(url, opciones);


    const tipo = respuesta.headers.get("content-type") || "";
    const datos = tipo.includes("application/json")
      ? await respuesta.json().catch(() => ({}))
      : null;

    if (!respuesta.ok) {
      throw new ErrorApi(
        extraerMensajeError(datos, respuesta.status),
        respuesta.status,
        datos
      );
    }

    return datos !== null ? datos : respuesta;
  } catch (error) {
    throw error;
  }
}

