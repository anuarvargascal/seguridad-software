// Robot periódico (servicio "worker") con dos ciclos independientes:
// - aprobación automática de profesionales
// - monitoreo de alertas de salud

#include <curl/curl.h>

#include <chrono>
#include <csignal>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <thread>

static volatile sig_atomic_t detener = 0;

static void manejar_senal(int) { detener = 1; }

static size_t acumular(void* datos, size_t tam, size_t n, void* destino) {
    static_cast<std::string*>(destino)->append(static_cast<char*>(datos), tam * n);
    return tam * n;
}

static long post_json(const std::string& url, const std::string& token, const std::string& cuerpo, std::string& respuesta) {
    CURL* curl = curl_easy_init();
    if (!curl) {
        return 0;
    }

    long codigo = 0;
    std::string encabezado_token = "X-Internal-Token: " + token;
    struct curl_slist* encabezados = nullptr;
    encabezados = curl_slist_append(encabezados, "Content-Type: application/json");
    encabezados = curl_slist_append(encabezados, encabezado_token.c_str());

    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, encabezados);
    curl_easy_setopt(curl, CURLOPT_POST, 1L);
    curl_easy_setopt(curl, CURLOPT_POSTFIELDS, cuerpo.c_str());
    curl_easy_setopt(curl, CURLOPT_POSTFIELDSIZE, static_cast<long>(cuerpo.size()));
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 10L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, acumular);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &respuesta);

    CURLcode rc = curl_easy_perform(curl);
    if (rc == CURLE_OK) {
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &codigo);
    }

    curl_slist_free_all(encabezados);
    curl_easy_cleanup(curl);
    return codigo;
}

static int leer_entero_env(const char* nombre, int defecto) {
    const char* valor = std::getenv(nombre);
    if (!valor) {
        return defecto;
    }
    try {
        int convertido = std::stoi(valor);
        return convertido > 0 ? convertido : defecto;
    } catch (...) {
        return defecto;
    }
}

// Abre el archivo de log en un directorio privado del contenedor (modo 0700,
// propiedad del usuario del robot), nunca en un directorio público como /tmp.
// La ruta se puede sobreescribir con WORKER_LOG_PATH.
static std::ofstream abrir_log() {
    const char* ruta_env = std::getenv("WORKER_LOG_PATH");
    const std::string ruta = (ruta_env && *ruta_env) ? ruta_env : "/var/log/robot/robot.log";

    std::ofstream log(ruta, std::ios::app);
    if (!log.is_open()) {
        std::cerr << "[robot] No se pudo abrir el log en " << ruta
                  << "; se registrará solo en la salida estándar." << std::endl;
    }
    return log;
}

static void registrar_log(std::ofstream& log, const std::string& texto) {
    std::cout << texto << std::endl;
    if (log.is_open()) {
        log << texto << '\n';
        log.flush();
    }
}

int main() {
    std::signal(SIGTERM, manejar_senal);
    std::signal(SIGINT, manejar_senal);

    const std::string backend = std::getenv("BACKEND_URL") ? std::getenv("BACKEND_URL") : "http://backend:8000";
    const char* token_env = std::getenv("WORKER_TOKEN");
    const std::string token = token_env ? token_env : "";
    if (token.size() < 32) {
        std::cerr << "[robot] WORKER_TOKEN es obligatorio y debe tener al menos 32 caracteres. "
                     "Genérelo con: python scripts/generar_secretos.py"
                  << std::endl;
        return 1;
    }

    const int respaldo = leer_entero_env("WORKER_INTERVAL_SECONDS", 60);
    const int approval_interval = leer_entero_env("APPROVAL_INTERVAL_SECONDS", respaldo);
    const int monitor_interval = leer_entero_env("MONITOR_INTERVAL_SECONDS", 1);

    std::ofstream log = abrir_log();
    curl_global_init(CURL_GLOBAL_DEFAULT);

    auto proxima_aprobacion = std::chrono::steady_clock::now();
    auto proximo_monitoreo = std::chrono::steady_clock::now();

    std::ostringstream inicio;
    inicio << "[robot] Iniciado. aprobación=" << approval_interval << "s monitoreo=" << monitor_interval << "s";
    registrar_log(log, inicio.str());

    while (!detener) {
        auto ahora = std::chrono::steady_clock::now();

        if (ahora >= proxima_aprobacion) {
            std::string respuesta;
            long codigo = post_json(backend + "/api/internal/aprobaciones/ejecutar", token, "{}", respuesta);
            std::ostringstream linea;
            linea << "[robot] documentación codigo=" << codigo << " respuesta=" << (respuesta.empty() ? "(vacía)" : respuesta);
            registrar_log(log, linea.str());
            proxima_aprobacion = ahora + std::chrono::seconds(approval_interval);
        }

        if (ahora >= proximo_monitoreo) {
            std::string respuesta;
            long codigo = post_json(backend + "/api/internal/alertas/evaluar", token, "{}", respuesta);
            std::ostringstream linea;
            linea << "[robot] monitoreo codigo=" << codigo << " respuesta=" << (respuesta.empty() ? "(vacía)" : respuesta);
            registrar_log(log, linea.str());
            proximo_monitoreo = ahora + std::chrono::seconds(monitor_interval);
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }

    registrar_log(log, "[robot] Detenido.");
    curl_global_cleanup();
    return 0;
}
