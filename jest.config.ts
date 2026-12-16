/* eslint-disable @typescript-eslint/no-var-requires */
/* eslint-disable import/no-commonjs */
const defineJestConfig = require("@tarojs/test-utils-react/dist/jest.js").default;

module.exports = defineJestConfig({
  testEnvironment: "jsdom",
  testMatch: ["<rootDir>/test/**/?(*.)+(spec|test).[jt]s?(x)"],
});
