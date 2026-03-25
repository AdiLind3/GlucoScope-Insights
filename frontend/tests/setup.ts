import '@testing-library/jest-dom'

// Recharts ResponsiveContainer requires ResizeObserver which jsdom does not implement
global.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
