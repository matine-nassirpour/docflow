/** @type {import('stylelint').Config} */
export default {
  extends: ['stylelint-config-standard-scss'],
  ignoreFiles: ['node_modules/**', 'dist/**', 'coverage/**', '.angular/**'],
  rules: {
    'declaration-no-important': true,
  },
};
