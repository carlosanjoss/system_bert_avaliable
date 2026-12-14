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
      if (await fetch("http://127.0.0.1:18765/api/session").catch(() => null)) break;
      await new Promise(resolve => setTimeout(resolve, 200));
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
        "id;texto\n1;Bom dia pessoal!\n2;Odeio esses negros imundos",
      ),
    });
    await p.selectOption("select", { label: "texto" });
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
