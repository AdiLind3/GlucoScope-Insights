import axios from 'axios'
import { useAppStore } from '@/store'

const client = axios.create({
  baseURL: '/api/v1',
  headers: { 'Content-Type': 'application/json' },
  timeout: 10_000,
})

let consecutiveNetworkFailures = 0
const OFFLINE_THRESHOLD = 3

client.interceptors.response.use(
  (response) => {
    consecutiveNetworkFailures = 0
    useAppStore.getState().setIsOffline(false)
    return response
  },
  (error) => {
    if (!error.response) {
      consecutiveNetworkFailures++
      if (consecutiveNetworkFailures >= OFFLINE_THRESHOLD) {
        useAppStore.getState().setIsOffline(true)
      }
    } else {
      consecutiveNetworkFailures = 0
      useAppStore.getState().setIsOffline(false)
    }
    return Promise.reject(error)
  }
)

export default client
