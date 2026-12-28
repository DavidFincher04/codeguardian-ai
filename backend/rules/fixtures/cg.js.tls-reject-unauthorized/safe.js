// Safe fixture for cg.js.tls-reject-unauthorized: keep validation enabled.
const https = require("https");

const agent = new https.Agent({ rejectUnauthorized: true });

module.exports = { agent };
