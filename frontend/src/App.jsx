import { ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import ChatPanel from "./components/ChatPanel";
import "./App.css";

function App() {
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: "#1a5cff",
          colorBgContainer: "#ffffff",
          borderRadius: 8,
          fontFamily:
            '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif',
        },
        components: {
          Button: {
            borderRadius: 8,
          },
          Input: {
            borderRadius: 8,
          },
        },
      }}
    >
      <div className="app-container">
        <ChatPanel />
      </div>
    </ConfigProvider>
  );
}

export default App;
