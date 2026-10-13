import { defineConfig } from 'orval';

export default defineConfig({
  ragworkbench: {
    input: process.env.OPENAPI_INPUT || '../docs/frontend-redesign/api/openapi-draft.json',
    output: {
      target: './src/api/generated/p0-endpoints.ts',
      schemas: './src/api/generated/model',
      client: 'react-query',
      httpClient: 'axios',
      mode: 'tags-split',
      mock: true,
      baseUrl: { getBaseUrlFromSpecification: true },
      override: {
        splitByContentType: true,
        formData: true,
      },
    },
  },
});
