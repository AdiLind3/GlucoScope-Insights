import axios from 'axios'
import { useAppStore } from '@/store'

const client = axios.create({
  baseURL: '/api/v1',
  headers: { 'Content-Type': 'application/json' },
  timeout: 30_000,
})

client.interceptors.response.use(
  (response) => {
    useAppStore.getState().setIsOffline(false)
    return response
  },
  (error) => {
    if (!error.response) {
      useAppStore.getState().setIsOffline(true)
    }
    return Promise.reject(error)
  }
)

export default client
