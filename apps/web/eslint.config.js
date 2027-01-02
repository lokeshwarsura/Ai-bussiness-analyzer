import js from '@eslint/js'
import jsxA11y from 'eslint-plugin-jsx-a11y'
import reactHooks from 'eslint-plugin-react-hooks'
import { defineConfig } from 'eslint/config'
import tseslint from 'typescript-eslint'

export default defineConfig(
  { ignores: ['dist', '.vercel', 'src/lib/api-types.ts'] },
  js.configs.recommended,
  tseslint.configs.recommended,
  jsxA11y.flatConfigs.recommended,
  reactHooks.configs.flat.recommended,
  { files: ['hosting/*.mjs'], languageOptions: { globals: { URL: false, process: false, console: false } } },
  {
    files: ['public/*.js'],
    languageOptions: { globals: { document: false, localStorage: false, matchMedia: false } },
  },
  { linterOptions: { reportUnusedDisableDirectives: 'error' } },
)
