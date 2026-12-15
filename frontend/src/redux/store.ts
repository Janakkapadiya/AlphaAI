import { configureStore } from '@reduxjs/toolkit'
import { useDispatch, useSelector } from 'react-redux'
import userReducer from './userSlice'

export const store = configureStore({
  reducer: {
    user: userReducer,
  },
})

// TypeScript types for the whole store, used by the hooks below.
export type RootState = ReturnType<typeof store.getState>
export type AppDispatch = typeof store.dispatch

// Use these instead of plain useSelector/useDispatch: they know the store's types.
export const useAppDispatch = useDispatch.withTypes<AppDispatch>()
export const useAppSelector = useSelector.withTypes<RootState>()
