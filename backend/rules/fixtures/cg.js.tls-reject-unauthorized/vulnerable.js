// Vulnerable fixture for cg.js.tls-reject-unauthorized.
const https = require("https");

const agent = new https.Agent({ rejectUnauthorized: false });

module.exports = { agent };
