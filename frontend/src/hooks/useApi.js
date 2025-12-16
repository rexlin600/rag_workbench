/**
 * API 调用 Hook
 */
import { useState, useCallback } from 'react';

/**
 * 通用的 API 调用 Hook
 * @param {Function} apiFunction - API 调用函数
 * @returns {Object} { loading, error, data, execute }
 */
export const useApi = (apiFunction) => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [data, setData] = useState(null);

  const execute = useCallback(async (...args) => {
    setLoading(true);
    setError(null);
    try {
      const result = await apiFunction(...args);
      setData(result);
      return result;
    } catch (err) {
      setError(err);
      throw err;
    } finally {
      setLoading(false);
    }
  }, [apiFunction]);

  return { loading, error, data, execute };
};

