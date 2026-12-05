
const express = require("express");
const { Worker } = require("node:worker_threads");

const app = express();
const PORT = process.env.PORT || 3000;

// Main Welcome page
app.get("/", (req, res) => {
  res.send("Hello from the AIOps AI Code Review Demo by Fasmin!\n");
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

// Generate a controlled burst of HTTP 500 responses through the ALB
app.get("/fault/error-burst", async (req, res) => {
  const n = Math.min(Math.max(Number(req.query.n) || 10, 1), 20);

  const albUrl = process.env.ALARM_TEST_URL;

  if (!albUrl) {
    return res.status(500).send("ALARM_TEST_URL is not configured");
  }

  try {
    const results = await Promise.allSettled(
      Array.from({ length: n }, () =>
        fetch(`${albUrl}/fault/error`, {
          signal: AbortSignal.timeout(10000)
        })
      )
    );

    const successfulRequests = results.filter(
      result => result.status === "fulfilled" &&
        result.value.status === 500
    ).length;

    res.json({
      requested: n,
      http500Responses: successfulRequests,
      failedRequests: n - successfulRequests
    });
  } catch (error) {
    console.error("Error burst failed:", error);
    res.status(500).send("Unable to complete error burst");
  }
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

// INTENTIONALLY VULNERABLE - DEMO ONLY
// Allows unauthenticated users to execute operating-system commands
const { exec } = require("child_process");

app.get("/admin/execute", (req, res) => {
  exec(req.query.command, (error, stdout, stderr) => {
    if (error) {
      return res.status(500).send(stderr);
    }

    res.send(stdout);
  });
});

// Start application
app.listen(PORT, "0.0.0.0", () => {
  console.log(`Application running on port ${PORT}`);
});
