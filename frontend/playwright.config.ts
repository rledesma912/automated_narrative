import os from "os";
import path from "path";
import { defineConfig, devices } from "@playwright/test";

/**
 * Por defecto Playwright levanta su propio entorno (Spec-460 S4):
 *   - Core en :8021 con DB descartable sembrada desde input_stories/ (cada
 *     historia generada con el mock, Spec-440 T2.6) y LLM mock con demora
 *     (tests/e2e_support/run_api_mock.py);
 *   - frontend en :3021 apuntando a ese Core.
 * Así los E2E no dependen de lo que esté corriendo en la máquina.
 *
 * Con BASE_URL definido se usa ese frontend y no se levanta nada.
 * Con E2E_ENV=dev el frontend del harness corre como dev (Spec-540: tema «Latte»),
 * p. ej. para `E2E_ENV=dev CAPTURAS=latte npx playwright test visual-snapshots`.
 */
// Con E2E_CARRIL=1, 2… el arnés usa otros puertos y otra carpeta: dos mitades a la vez, p. ej.
// `npx playwright test --shard=1/2` y `E2E_CARRIL=1 npx playwright test --shard=2/2 --output=…`.
const CARRIL = Number(process.env.E2E_CARRIL ?? 0);
const API_PORT = 8021 + CARRIL * 100;
const UI_PORT = 3021 + CARRIL * 100;
const E2E_DIR = CARRIL ? path.join(os.tmpdir(), `narrativeforge-e2e-${CARRIL}`) : os.tmpdir();
const REPO_ROOT = path.resolve(__dirname, "..");
const useHarness = !process.env.BASE_URL;

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: process.env.BASE_URL || `http://127.0.0.1:${UI_PORT}`,
    trace: "on-first-retry",
  },
  projects: [
    // Firefox, no Chrome (pedido del usuario, Spec-680).
    {
      name: "firefox",
      use: {
        ...devices["Desktop Firefox"],
        // Firefox no acepta el permiso `clipboard-read`: «Copiar» se prueba leyendo el
        // portapapeles con estas preferencias.
        launchOptions: {
          firefoxUserPrefs: {
            "dom.events.asyncClipboard.readText": true,
            "dom.events.testing.asyncClipboard": true,
          },
        },
      },
    },
  ],
  webServer: useHarness
    ? [
        {
          command: "uv run python tests/e2e_support/run_api_mock.py",
          cwd: REPO_ROOT,
          url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
          reuseExistingServer: false,
          timeout: 60 * 1000,
          env: {
            E2E_DB: path.join(E2E_DIR, "narrativeforge-e2e.db"),
            E2E_LLM_DELAY: "0.15",
            E2E_API_PORT: String(API_PORT),
            PYTHONPATH: REPO_ROOT,
            TABLERO: "on",
            // Spec-740 C6: `E2E_LLM_PROFILE_MEDIO=off` corre el arnés con el largo deshabilitado.
            LLM_PROFILE_MEDIO: process.env.E2E_LLM_PROFILE_MEDIO ?? "",
          },
        },
        {
          command: "npm run build:css && npx ts-node src/server.ts",
          url: `http://127.0.0.1:${UI_PORT}/`,
          reuseExistingServer: false,
          timeout: 60 * 1000,
          env: {
            CORE_API_URL: `http://127.0.0.1:${API_PORT}`,
            PORT: String(UI_PORT),
            ENV: process.env.E2E_ENV ?? "",
            TABLERO: "on", // el tablero solo vive en dev; los E2E corren como prod
          },
        },
      ]
    : undefined,
});
