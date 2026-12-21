import { useEffect, useRef, useState } from "react";
import { backend } from "@/utils/backend";

export type RequestState<T> =
  | { status: "loading" | "failed"; data?: undefined }
  | { status: "ready"; data: T };

// Only the most recent request may update this section, including its error state.
export function useRequest<T>(load: () => Promise<T>) {
  const [state, setState] = useState<RequestState<T>>({ status: "loading" });
  const sequence = useRef(0);
  const run = async (request = load) => {
    const id = ++sequence.current;
    setState({ status: "loading" });
    try {
      const data = await request();
      if (id === sequence.current) setState({ status: "ready", data });
    } catch {
      if (id === sequence.current) setState({ status: "failed" });
    }
  };
  useEffect(() => {
    void run();
    return () => { sequence.current++; };
  }, []);
  return { ...state, run, retry: () => run() };
}

export async function fetchList<T>(name: string, data: Record<string, unknown>): Promise<T[]> {
  const { result } = await backend.callFunction({ name, data });
  if (result?.code !== 0 || !Array.isArray(result.data)) throw new Error("列表加载失败");
  return result.data;
}
