import fs from "node:fs";
import http from "node:http";
import https from "node:https";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DIST_DIR = path.join(__dirname, "dist");
const PORT = Number(process.env.PORT || 8082);
const HOST = process.env.HOST || "0.0.0.0";
const FORCE_HTTP = process.argv.includes("--http");

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".json": "application/json; charset=utf-8",
  ".webmanifest": "application/manifest+json; charset=utf-8",
  ".ico": "image/x-icon",
};

function requestHandler(req, res) {
  const urlPath = (req.url || "/").split("?")[0];
  const firmware = urlPath.startsWith("/firmware/");
  if (
    firmware &&
    !/^\/firmware\/(manifest\.json|CoCoNac-[0-9.]+-[0-9]+\.ota\.bin)$/.test(urlPath)
  ) {
    res.writeHead(404).end();
    return;
  }
  const safePath = path.normalize(urlPath).replace(/^(\.\.[/\\])+/, "");
  let filePath = path.join(DIST_DIR, safePath === "/" ? "index.html" : safePath);

  if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    if (firmware) {
      res.writeHead(404).end();
      return;
    }
    filePath = path.join(DIST_DIR, "index.html");
  }

  const ext = path.extname(filePath).toLowerCase();
  res.writeHead(200, {
    "Content-Type": MIME_TYPES[ext] || "application/octet-stream",
    "Cache-Control": firmware ? "no-store" : ext === ".html" ? "no-cache" : "public, max-age=86400",
  });
  fs.createReadStream(filePath).pipe(res);
}

const certDir = process.env.COCO_CERT_DIR || path.join(__dirname, "certs");
const keyPath = path.join(certDir, "localhost-key.pem");
const certPath = path.join(certDir, "localhost-cert.pem");

if (!FORCE_HTTP && fs.existsSync(keyPath) && fs.existsSync(certPath)) {
  const options = {
    key: fs.readFileSync(keyPath),
    cert: fs.readFileSync(certPath),
  };
  https.createServer(options, requestHandler).listen(PORT, HOST, () => {
    console.log(`CoCo Web App running over HTTPS at https://localhost:${PORT}`);
  });
} else {
  http.createServer(requestHandler).listen(PORT, HOST, () => {
    console.log(`CoCo Web App running over HTTP at http://localhost:${PORT}`);
  });
}
