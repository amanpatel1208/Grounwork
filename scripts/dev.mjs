import { spawn } from "node:child_process";
import path from "node:path";

const bin = path.resolve("node_modules/.bin");
const children = [];

function run(name, command, args, color) {
  const child = spawn(command, args, {
    cwd: process.cwd(),
    env: process.env,
    stdio: ["ignore", "pipe", "pipe"]
  });

  const prefix = `\x1b[${color}m[${name}]\x1b[0m `;
  const pipe = (stream, target) => {
    let buffer = "";
    stream.setEncoding("utf8");
    stream.on("data", (chunk) => {
      buffer += chunk;
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) target.write(prefix + line + "\n");
    });
  };
  pipe(child.stdout, process.stdout);
  pipe(child.stderr, process.stderr);

  child.on("exit", (code) => {
    if (code && code !== 0) process.stderr.write(`${prefix}exited with code ${code}\n`);
  });

  children.push(child);
  return child;
}

run("api", "python3", ["-m", "uvicorn", "backend.main:app", "--reload", "--reload-dir", "backend", "--host", "127.0.0.1", "--port", "8788"], "36");
run("web", path.join(bin, "vite"), ["--config", "frontend/vite.config.ts"], "35");

function shutdown() {
  for (const child of children) {
    if (!child.killed) child.kill("SIGTERM");
  }
  setTimeout(() => process.exit(0), 200);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
