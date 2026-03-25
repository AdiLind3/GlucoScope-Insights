import type { Config } from 'tailwindcss'

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          green:   '#059669',
          amber:   '#F59E0B',
          orange:  '#EA580C',
          red:     '#DC2626',
          darkred: '#991B1B',
        },
        surface: {
          base:   '#0A0A0F',
          card:   '#111827',
          hover:  '#1F2937',
          border: '#1F2937',
        },
      },
    },
  },
  plugins: [],
} satisfies Config
