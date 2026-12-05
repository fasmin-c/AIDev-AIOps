
const express = require("express");
const { Worker } = require("node:worker_threads");

const app = express();
const PORT = process.env.PORT || 3000;

// Main Welcome page
app.get("/", (req, res) => {
  res.send("Hello from the AIOps AI Code Review Demo!\n");
});

// Health check for the Application Load Balancer
app.get("/health", (req, res) => {
  res.status(200).json({ status: "ok" });
});

// Simulate a slow response (8 seconds)
app.get("/fault/slow", async (req, res) => {
  await new Promise(resolve => setTimeout(resolve, 8000));
  res.send("Slow response simulated");
});

// Simulate an HTTP 500 server error
app.get("/fault/error", (req, res) => {
  res.status(500).send("Simulated server error");
});

// Generate a controlled burst of HTTP 500 responses
app.get("/fault/error-burst", async (req, res) => {
  const n = Math.min(Math.max(Number(req.query.n) || 10, 1), 20);

  const results = await Promise.allSettled(
    Array.from({ length: n }, () =>
      fetch(`http://127.0.0.1:${PORT}/fault/error`)
    )
  );

  res.send(`Generated ${results.length} error requests`);
});

// Simulate high CPU usage for 120 seconds
app.get("/fault/cpu", (req, res) => {
  const worker = new Worker(
    "const end = Date.now() + 120000; while (Date.now() < end) {}",
    { eval: true }
  );

  worker.on("error", error => {
    console.error("CPU worker error:", error);
  });

  res.send("CPU usage simulation started for 120 seconds\n");
});

// Start application
app.listen(PORT, "0.0.0.0", () => {
  console.log(`Application running on port ${PORT}`);
});
