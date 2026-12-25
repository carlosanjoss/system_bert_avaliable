const { chromium } = require("playwright");
const fs = require("node:fs"),
  os = require("node:os"),
  path = require("node:path");
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "radar-test-"));
const server = require("node:child_process").spawn(
  ".venv/Scripts/python.exe",
  ["app.py"],
  { env: { ...process.env, PORT: "18765", RADAR_DATA: tmp }, stdio: "inherit" },
);
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const p = await browser.newPage({ viewport: { width: 1360, height: 850 } });
    p.on("pageerror", console.error);
    for (let i = 0; i < 60; i++) {
      if (await fetch("http://127.0.0.1:18765/api/session").catch(() => null))
        break;
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    await p.goto("http://127.0.0.1:18765");
    const click = (name) => p.getByText(name, { exact: true }).first().click();
    await p.waitForSelector("form");
    await p.screenshot({ path: "login.png" });
    await p.fill("[name=user]", "teste");
    await p.fill("[name=password]", require("crypto").randomUUID());
    await click("Criar acesso");
    await p.waitForSelector("select");
    await p.screenshot({ path: "home.png" });
    await p.setViewportSize({ width: 390, height: 844 });
    await p.screenshot({ path: "mobile.png", fullPage: true });
    await p.setInputFiles("input[type=file]", {
      name: "exemplo.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(
        process.env.PREVIEW_ONLY
          ? "tipo;texto;canal;autor;data;id\ncanal;;Radar;;01/01;001\nvideo;Olá,  mundo!;Radar;Teste;02/01;002\n" +
              "comentario;Exemplo de comentário para conferir a normalização do texto.;Radar;Ana;03/01;003\n".repeat(
                26,
              )
          : "id;texto\n1;Bom dia pessoal!\n2;Odeio esses negros imundos",
      ),
    });
    await p
      .locator("thead")
      .getByRole("button", { name: "texto", exact: true })
      .click();
    await p
      .locator(".inspect-text")
      .nth(process.env.PREVIEW_ONLY ? 1 : 0)
      .click();
    await p.getByText("Após a normalização", { exact: true }).waitFor();
    if ((await p.locator("select").inputValue()) !== "1")
      throw Error("coluna incorreta");
    if (process.env.PREVIEW_ONLY) {
      await p.screenshot({ path: "preview-mobile.png", fullPage: true });
      await p.setViewportSize({ width: 1360, height: 850 });
      await p.screenshot({ path: "preview-desktop.png", fullPage: true });
      await p.getByRole("button", { name: "Últimas linhas" }).click();
      await p.getByText("Primeiras linhas").waitFor();
      await p.getByRole("button", { name: "Primeiras linhas" }).click();
      await p.getByText("Ignorada", { exact: true }).waitFor();
      await click("Histórico");
      await click("exemplo.csv");
      await p.locator("thead").waitFor();
      await click("Só normalizar");
      await click("Normalizar CSV");
      await p.locator(".norm-stats").waitFor();
      await p.getByText("Salvo", { exact: true }).waitFor();
      if (
        !(await p.locator("thead .normalized-col").textContent()).includes(
          "text_normalized",
        )
      )
        throw Error("falta a coluna normalizada");
      await p.screenshot({ path: "c0.png", fullPage: true });
      const results = p.locator(".results");
      await results.getByRole("link", { name: "Baixar CSV" }).waitFor();
      await results.locator("tbody tr").first().waitFor();
      if (await results.locator("tbody tr").first().locator("td").nth(1).textContent() !== "Olá, mundo!")
        throw Error("Texto normalizado incorreto");
      await results.getByRole("button", { name: "Próximos resultados" }).click();
      await results.getByText("Linhas 22–28").waitFor();
      await results.getByRole("spinbutton").fill("2");
      await results.getByRole("button", {name: "Ir", exact: true}).click();
      await results.getByRole("button", {name: "Detalhes da linha 2", exact: true}).click();
      await results.locator(".expanded").waitFor();
      await p.setViewportSize({ width: 390, height: 844 });
      if (await p.evaluate(() => document.documentElement.scrollWidth > innerWidth))
        throw Error("Tabela excedeu a tela");
      await p.setViewportSize({ width: 1360, height: 850 });
      const [csv] = await Promise.all([
        p.waitForEvent("download"),
        click("Baixar CSV"),
      ]);
      const header = fs.readFileSync(await csv.path(), "utf8").split("\n")[0];
      if (
        !header.includes("text_normalized") ||
        header.includes("binary_label")
      )
        throw Error("exportação C0");
      await p.getByRole("switch", { name: /Tipos de ódio/ }).click();
      if (
        !(await p.getByRole("switch", { name: /Detecção de ódio/ }).isChecked())
      )
        throw Error("C1 não selecionada");
      console.log("preview OK");
      return;
    }
    await click("Iniciar análise");
    await p.getByText("Baixar CSV").waitFor({ timeout: 120000 });
    await click("Histórico");
    await click("exemplo.csv");
    await p.getByRole("switch", { name: /Tipos de ódio/ }).click();
    await click("Executar camadas");
    await p.getByText("Baixar CSV").waitFor({ timeout: 120000 });
    const [dl] = await Promise.all([
      p.waitForEvent("download"),
      click("Baixar CSV"),
    ]);
    if (!fs.readFileSync(await dl.path(), "utf8").includes("score_racism"))
      throw Error("missing result");
    await p.click("[title=Sair]");
    await p.waitForSelector("form");
    console.log("browser OK");
  } finally {
    await browser.close();
  }
})()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => server.kill());
