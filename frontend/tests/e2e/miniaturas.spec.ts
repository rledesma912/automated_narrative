import { test, expect } from "@playwright/test";
import { storyIdByTitle } from "./support/stories";

/**
 * Spec-790 §10.7 (T5.6): la sección «Miniaturas» sin usar la GPU: el menú, la lista, el
 * formulario que se guarda solo, subir un boceto con su vista previa, el color que esconde
 * el tono y «Armar las miniaturas» que avisa lo que falta. Arnés con DB descartable.
 */
let STORY_ID = "";
test.beforeAll(async ({ request }) => {
  STORY_ID = await storyIdByTitle(request, "El monte prohibido");
});

test.describe.configure({ mode: "serial" });
test.skip(!!process.env.BASE_URL, "Sube bocetos: solo contra el arnés con DB descartable");

// Un PNG de 1 × 1.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

test("«Miniaturas» en el menú lleva a la lista y a la historia", async ({ page }) => {
  await page.goto("/");
  await page.locator('aside a[href="/miniaturas"]').click();
  await page.waitForURL(/\/miniaturas$/);
  await page.locator(`[data-miniatura-historia="${STORY_ID}"]`).first().click();
  await page.waitForURL(new RegExp(`/miniaturas/${STORY_ID}$`));
  await expect(page.locator("[data-miniatura]")).toBeVisible();
  await expect(page.locator("h3")).toContainText(["¿Quién va", "El personaje", "El escenario", "El color", "Las miniaturas"]);
});

test("el formulario se guarda solo y el boceto se ve después de subirlo", async ({ page, request }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  await page.locator("#m-figura").fill("Una criatura altísima y flaca, con los ojos blancos que brillan.");
  await page.locator('[data-boceto="personaje"] [data-subir-boceto]').setInputFiles({
    name: "personaje.png", mimeType: "image/png", buffer: PNG,
  });
  await expect(page.locator('[data-boceto="personaje"] [data-boceto-img]')).toBeVisible();
  await expect(page.locator("#m-figura")).toHaveValue(/criatura altísima/);
  const vista = await (await request.get(`/api/v1/stories/${STORY_ID}/thumbnail`)).json();
  expect(vista.input.character_sketch).toBe("bocetos/personaje.png");
});

test("la casilla «Lo dibujé en el lugar donde va» y «¿Qué está haciendo?» se guardan solos (Spec-840)", async ({ page, request }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  await page.locator("#m-accion").fill("Está entrando por la ventana, agarrado del marco");
  await page.locator('input[name="en_su_lugar"]').check();
  await expect.poll(async () => (await (await request.get(`/api/v1/stories/${STORY_ID}/thumbnail`)).json()).input)
    .toMatchObject({ en_su_lugar: true, figure_action: "Está entrando por la ventana, agarrado del marco" });
  await page.reload();
  await expect(page.locator('input[name="en_su_lugar"]')).toBeChecked();
  await page.locator('input[name="en_su_lugar"]').uncheck();
  await expect.poll(async () => (await (await request.get(`/api/v1/stories/${STORY_ID}/thumbnail`)).json()).input.en_su_lugar)
    .toBe(false);
});

test("la luz se elige y se guarda sola (Spec-890)", async ({ page }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  await expect(page.locator('input[name="light"][value="oscuro"]')).toBeChecked();
  const guardado = page.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith("/thumbnail"));
  await page.locator(".opcion-forge", { hasText: "Una luz cerca" }).click();
  expect((await guardado).status()).toBe(200);
  await page.reload();
  await expect(page.locator('input[name="light"][value="cerca"]')).toBeChecked();
});

test("blanco y negro esconde el tono", async ({ page }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  await expect(page.locator("[data-tono]")).toBeVisible();
  await page.locator('label:has(input[name="color"][value="byn"])').click();
  await expect(page.locator("[data-tono]")).toBeHidden();
  await page.reload();
  await expect(page.locator('input[name="color"][value="byn"]')).toBeChecked();
});

test("«Armar las miniaturas» sin el boceto del escenario avisa lo que falta", async ({ page }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  let jobs = 0;
  page.on("request", (r) => r.method() === "POST" && r.url().includes("/jobs") && jobs++);
  await page.locator("[data-armar]").click();
  await page.locator("#forge-confirm").getByRole("button", { name: "Armar" }).click();
  await expect(page.locator("[data-armar-error]")).toContainText("Falta el boceto del escenario");
  expect(jobs).toBe(1);
});

test("el texto se guarda solo y se eligen las palabras en color (Spec-850)", async ({ page, request }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  const titulo = async () => (await (await request.get(`/api/v1/stories/${STORY_ID}/thumbnail`)).json()).titulo;
  await page.locator("#m-texto").fill("No abras la puerta");
  await expect(page.locator("[data-palabra]")).toHaveCount(4);
  await expect(page.locator('[data-palabra][value="3"]')).toBeChecked();
  await page.locator('label:has([data-palabra][value="1"])').click();
  await expect.poll(async () => (await titulo()).acento).toEqual([1, 3]);
  await page.locator('label:has([data-color-texto][value="naranja"])').click();
  await expect.poll(async () => (await titulo()).color).toBe("naranja");
  await expect(page.locator("[data-poner-texto]")).toBeDisabled();
  await page.locator("#m-texto").fill("x".repeat(61));
  await expect(page.locator("[data-texto-error]")).toContainText("60 letras");
});

test("al volver al texto no se corre la página entera (Spec-950)", async ({ page }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  await page.evaluate(() => sessionStorage.setItem("forge:miniatura-texto", "1"));
  await page.reload();
  await expect(page.locator("[data-titulo] h3")).toBeInViewport();
  // El texto se busca corriendo el panel; el menú y el resto del sitio no se mueven.
  expect(await page.evaluate(() => [document.body.scrollTop, document.documentElement.scrollTop])).toEqual([0, 0]);
  // Lo que se posiciona adentro del panel no se escapa: en Chrome un campo oculto de «Subir el
  // boceto» estiraba la página por debajo de la pantalla, y buscar el texto la corría entera.
  const sueltos = await page.evaluate(() => {
    const main = document.querySelector("main")!;
    return [...main.querySelectorAll<HTMLElement>("*")].filter(
      (e) => getComputedStyle(e).position === "absolute" && e.offsetParent !== null && !main.contains(e.offsetParent),
    ).length;
  });
  expect(sueltos).toBe(0);
  await page.locator("main").evaluate((m) => m.scrollTo(0, 0));
  await expect(page.getByRole("link", { name: "Volver a las miniaturas" })).toBeInViewport();
});

test("el texto se acomoda a mano: moverlo, agrandarlo, los renglones y la foto (Spec-950)", async ({ page, request }) => {
  const id = await storyIdByTitle(request, "La ofrenda"); // el arnés le deja una tanda armada
  const puesto = async () => {
    const v = await (await request.get(`/api/v1/stories/${id}/thumbnail`)).json();
    return v.batches[0].titles.find((t: { design: string }) => t.design === "grande");
  };
  await page.goto(`/miniaturas/${id}`);
  await page.locator("#m-texto").fill("No abras la puerta");
  await expect(page.locator("[data-palabra]")).toHaveCount(4);
  await page.locator("[data-poner-texto]").click();
  await expect(page.locator("[data-titulo-opcion]")).toHaveCount(2);
  const antes = await puesto();

  const dialogo = page.locator("[data-acomodar-dialogo]");
  const texto = page.locator("[data-acomodar-texto]");
  const guardar = page.locator("[data-acomodar-guardar]");
  const abrir = async () => {
    await page.locator('[data-titulo-opcion="grande"] [data-acomodar]').click();
    await expect(guardar).toBeEnabled();
  };

  // Cancelar no toca nada.
  await abrir();
  if (process.env.CAPTURA) await page.screenshot({ path: process.env.CAPTURA });
  await texto.press("ArrowDown");
  await page.locator("[data-acomodar-cancelar]").click();
  await expect(dialogo).toBeHidden();
  expect(await puesto()).toEqual(antes);

  // Con las flechas y arrastrando.
  await abrir();
  await texto.press("ArrowRight");
  const a = (await texto.boundingBox())!;
  await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
  await page.mouse.down();
  await page.mouse.move(a.x + a.width / 2 + 90, a.y + a.height / 2 + 20, { steps: 4 });
  await page.mouse.up();
  const b = (await texto.boundingBox())!;
  expect(Math.round(b.x - a.x)).toBe(90);
  await guardar.click();
  await expect(dialogo).toBeHidden();
  await expect(page.locator("[data-titulo] h3")).toBeInViewport();
  const movido = await puesto();
  expect(movido.x).toBeGreaterThan(antes.x + 90);
  expect({ ...movido, x: 0, y: 0, place: 0 }).toEqual({ ...antes, x: 0, y: 0, place: 0 });

  // Más chico, en otra cantidad de renglones y en la otra foto.
  await abrir();
  await page.locator('label:has([name="acomodar_renglones"][value="2"])').click();
  await page.locator("[data-acomodar-letra]").fill("60");
  await page.locator('[name="acomodar_foto"]:not(:checked) ~ span').first().click();
  await expect(guardar).toBeEnabled();
  await guardar.click();
  await expect(dialogo).toBeHidden();
  await expect.poll(async () => (await puesto()).px).toBe(60);
  const cambiado = await puesto();
  expect(cambiado.lines).toHaveLength(2);
  expect(cambiado.template).not.toBe(antes.template);
});

test("la IA lee la escena, se corrige y pregunta antes de pisarla (Spec-960)", async ({ page, request }) => {
  await page.goto(`/miniaturas/${STORY_ID}`);
  await page.locator('[data-boceto="escenario"] [data-subir-boceto]').setInputFiles({
    name: "escenario.png", mimeType: "image/png", buffer: PNG,
  });
  await expect(page.locator('[data-boceto="escenario"] [data-boceto-img]')).toBeVisible();
  await page.locator("[data-leer-escena]").click();
  await expect(page.locator("#m-escena")).toHaveValue(/La criatura entra por la ventana/, { timeout: 20000 });
  await expect(page.locator("[data-miedo]")).toContainText("ya está adentro");

  await page.locator("#m-escena").fill("Se asoma apenas, la vemos desde el pasillo.");
  const escena = async () => (await (await request.get(`/api/v1/stories/${STORY_ID}/thumbnail`)).json()).input.scene_text;
  await expect.poll(escena).toBe("Se asoma apenas, la vemos desde el pasillo.");
  await page.reload();
  await page.locator("[data-leer-escena]").click();
  await page.locator("#forge-confirm").getByRole("button", { name: "Leer de nuevo" }).click();
  await expect(page.locator("#m-escena")).toHaveValue(/La criatura entra por la ventana/, { timeout: 20000 });
  expect(await escena()).toBe("");
});

test("la IA lee la escena, se ve la maqueta y se elige el encuadre (Spec-970)", async ({ page, request }) => {
  const id = await storyIdByTitle(request, "La ofrenda");
  const vista = async () => (await request.get(`/api/v1/stories/${id}/thumbnail`)).json();
  await page.goto(`/miniaturas/${id}`);
  await page.locator("#m-figura").fill("Una sombra altísima.");
  for (const tipo of ["personaje", "escenario"]) {
    await page.locator(`[data-boceto="${tipo}"] [data-subir-boceto]`).setInputFiles({ name: `${tipo}.png`, mimeType: "image/png", buffer: PNG });
    await expect(page.locator(`[data-boceto="${tipo}"] [data-boceto-img]`)).toBeVisible();
  }
  await page.locator("[data-leer-escena]").click();
  await expect(page.locator("[data-maqueta] img")).toHaveCount(2, { timeout: 30_000 });
  await expect(page.locator('[data-aviso="luz"]')).toBeVisible();
  await expect(page.locator("[data-maqueta-vieja]")).toBeHidden();
  if (process.env.CAPTURA) await page.locator("[data-escena]").screenshot({ path: process.env.CAPTURA.replace(".png", "-escena.png") });

  await page.locator("[data-maqueta] .opcion-forge", { hasText: "Más de cerca" }).click();
  await expect.poll(async () => (await vista()).input.framing).toBe("2");
  await expect(page.locator("[data-maqueta-vieja]")).toBeHidden();

  // Corregir la escena deja vieja la maqueta; «Ver cómo queda ahora» conserva lo suyo.
  await page.locator("#m-escena").fill("Se asoma desde la izquierda.");
  await page.locator("[data-ver-como-queda]").click();
  await expect.poll(async () => (await vista()).mockup?.viejo, { timeout: 30_000 }).toBe(false);
  await expect(page.locator("#m-escena")).toHaveValue("Se asoma desde la izquierda.");
});
