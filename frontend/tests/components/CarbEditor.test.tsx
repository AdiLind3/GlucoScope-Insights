import { render, screen, fireEvent } from '@testing-library/react'
import { useState } from 'react'
import CarbEditor, { type FoodItem } from '@/features/meals/CarbEditor'

function Wrapper({ initial = [] }: { initial?: FoodItem[] }) {
  const [items, setItems] = useState<FoodItem[]>(initial)
  return <CarbEditor items={items} onChange={setItems} />
}

function addItem(name: string, carbs: string) {
  fireEvent.change(screen.getByPlaceholderText('Food name'), { target: { value: name } })
  fireEvent.change(screen.getByPlaceholderText('g'), { target: { value: carbs } })
  // Click the plus button (last button in the form row)
  const buttons = screen.getAllByRole('button')
  fireEvent.click(buttons[buttons.length - 1])
}

it('adds a food item when name and positive carbs are provided', () => {
  render(<Wrapper />)
  addItem('Rice', '45')
  expect(screen.getByText('Rice')).toBeInTheDocument()
})

it('shows item carb count after adding an item', () => {
  render(<Wrapper />)
  addItem('Rice', '45')
  expect(screen.getAllByText('45g').length).toBeGreaterThanOrEqual(1)
})

it('does not add item when carbs is zero', () => {
  render(<Wrapper />)
  addItem('Rice', '0')
  expect(screen.queryByText('Rice')).not.toBeInTheDocument()
})

it('does not add item when name is empty', () => {
  render(<Wrapper />)
  addItem('', '30')
  expect(screen.queryByText('Total carbs')).not.toBeInTheDocument()
})

it('removes an item when minus button is clicked', () => {
  render(<Wrapper initial={[{ name: 'Bread', carbs: 20 }]} />)
  expect(screen.getByText('Bread')).toBeInTheDocument()
  const removeBtn = screen.getAllByRole('button')[0]
  fireEvent.click(removeBtn)
  expect(screen.queryByText('Bread')).not.toBeInTheDocument()
})

it('sums total carbs for multiple items', () => {
  render(<Wrapper initial={[{ name: 'A', carbs: 20 }, { name: 'B', carbs: 30 }]} />)
  expect(screen.getByText('50g')).toBeInTheDocument()
})
