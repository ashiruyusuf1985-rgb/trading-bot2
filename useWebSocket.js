import { useEffect, useRef, useState, useCallback } from "react";
import { wsUrl } from "../api.js";

/**
 * Connects to the backend's multiplexed /ws endpoint and keeps a live
 * map of channel -> latest payload, plus rolling event logs for
 * channels that represent discrete events (trade_opened, trade_update,
 * trade_closed).
 */
export function useWebSocket() {
  const [channels, setChannels] = useState({});
  const [connected, setConnected] = useState(false);
  const [events, setEvents] = useState([]);
  const wsRef = useRef(null);
  const retryRef = useRef(null);

  const connect = useCallback(() => {
    const socket = new WebSocket(wsUrl());
    wsRef.current = socket;

    socket.onopen = () => {
      setConnected(true);
    };

    socket.onmessage = (msg) => {
      try {
        const envelope = JSON.parse(msg.data);
        const { channel, data } = envelope;
        if (!channel) return;

        if (["trade_opened", "trade_update", "trade_closed"].includes(channel)) {
          setEvents((prev) => [{ channel, data, ts: Date.now() }, ...prev].slice(0, 50));
        }

        setChannels((prev) => ({ ...prev, [channel]: data }));
      } catch (e) {
        // ignore malformed frames
      }
    };

    socket.onclose = () => {
      setConnected(false);
      retryRef.current = setTimeout(connect, 2000);
    };

    socket.onerror = () => {
      socket.close();
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (retryRef.current) clearTimeout(retryRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, [connect]);

  return { channels, connected, events };
}
