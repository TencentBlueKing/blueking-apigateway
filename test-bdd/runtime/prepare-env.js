const fs = require('fs');
const path = require('path');

const ENV_JSON = path.join(__dirname, '.test-env.json');

function readExistingConfig() {
  if (!fs.existsSync(ENV_JSON)) {
    return {};
  }

  return JSON.parse(fs.readFileSync(ENV_JSON, 'utf-8'));
}

function firstNonEmpty(...values) {
  for (const value of values) {
    if (typeof value === 'string' && value.length > 0) {
      return value;
    }
  }

  return '';
}

const nextConfig = {
  ...readExistingConfig(),
};

const overrides = {
  url: firstNonEmpty(process.env.TEST_BDD_URL, process.env.TEST_BDD_MAKE_URL),
  user: firstNonEmpty(process.env.TEST_BDD_USER, process.env.TEST_BDD_MAKE_USER),
  password: firstNonEmpty(process.env.TEST_BDD_PASSWORD, process.env.TEST_BDD_MAKE_PASSWORD),
  cookie: firstNonEmpty(process.env.TEST_BDD_COOKIE, process.env.TEST_BDD_MAKE_COOKIE),
};

for (const [key, value] of Object.entries(overrides)) {
  if (value) {
    nextConfig[key] = value;
  }
}

if (!nextConfig.url || (!nextConfig.password && !nextConfig.cookie)) {
  console.error('Set url and either password or cookie in runtime/.test-env.json, or pass them to make test-bdd.');
  process.exit(1);
}

fs.writeFileSync(ENV_JSON, `${JSON.stringify(nextConfig, null, 2)}\n`);

console.log(
  JSON.stringify({
    url: nextConfig.url || '',
    user: nextConfig.user || '',
    hasPassword: Boolean(nextConfig.password),
    hasCookie: Boolean(nextConfig.cookie),
  })
);
