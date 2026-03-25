import { glucoseToGlowZone } from '../../src/types/live'

// Boundary: <54 is 'very-low', 54 starts 'low'
test('glucoseToGlowZone(53) returns very-low', () => {
  expect(glucoseToGlowZone(53)).toBe('very-low')
})

test('glucoseToGlowZone(54) returns low', () => {
  expect(glucoseToGlowZone(54)).toBe('low')
})

// Boundary: <70 is 'low', 70 starts 'in-range'
test('glucoseToGlowZone(69) returns low', () => {
  expect(glucoseToGlowZone(69)).toBe('low')
})

test('glucoseToGlowZone(70) returns in-range', () => {
  expect(glucoseToGlowZone(70)).toBe('in-range')
})

// Boundary: <=180 is 'in-range', 181 starts 'high'
test('glucoseToGlowZone(180) returns in-range', () => {
  expect(glucoseToGlowZone(180)).toBe('in-range')
})

test('glucoseToGlowZone(181) returns high', () => {
  expect(glucoseToGlowZone(181)).toBe('high')
})

// Boundary: <=250 is 'high', 251 starts 'very-high'
test('glucoseToGlowZone(250) returns high', () => {
  expect(glucoseToGlowZone(250)).toBe('high')
})

test('glucoseToGlowZone(251) returns very-high', () => {
  expect(glucoseToGlowZone(251)).toBe('very-high')
})
