const express = require("express");

const app = express();
const PORT = process.env.PORT || 3000;

// Main Welcome page
app.get("/", (req, res) => {
  res.send("Hello from the AIOps AI Code Review Demo!\n");
});

// Health check
app.get("/health", (req, res) => {
  res.status(200).json({ status: "ok" });
});

// Simulate slow response
app.get("/fault/slow", async (req, res) => {
  await new Promise(resolve => setTimeout(resolve, 8000));
  res.send("Slow response simulated");
});

// Simulate server error
app.get("/fault/error", (req, res) => {
  res.status(500).send("Simulated server error");
});
//call fault/error through LB so the ALB counts the 5xx response 

app.get("/fault/error-burst", async (req,res) => {

    const n= Number(req.query.n) || 10;
    await Promise.allSettled(
        Array.from({ length: n}, () =>
        fetch ('http://${req.headers.host}/fault/error'),
    ),
    );
});

// Simulate high CPU usage
app.get("/fault/cpu", (req, res) => {
  new Worker ("const end = Date.now() + 120000; while (Date.now() < end) {}", {
   eval:true
  });

  res.send("burning CPU for 120 seconds\n");
});

app.listen(PORT, "0.0.0.0", () => {
  console.log('Application running on port ${PORT}');
});
