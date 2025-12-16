import {
  ApiOutlined,
  CloudServerOutlined,
  DatabaseOutlined,
  FileTextOutlined,
  FolderOpenOutlined,
  FolderOutlined,
  NodeIndexOutlined,
  PartitionOutlined,
  ScissorOutlined,
  SearchOutlined,
  SettingOutlined,
  ToolOutlined,
  UploadOutlined
} from '@ant-design/icons';
import { Layout, Menu, theme } from 'antd';
import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';

const { Header, Sider, Content } = Layout;

const MainLayout = ({ children }) => {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const {
    token: { colorBgContainer },
  } = theme.useToken();

  const menuItems = [
    {
      key: 'function-debug',
      icon: <ToolOutlined />,
      label: '功能调试',
      children: [
        {
          key: '/function-debug/load',
          icon: <UploadOutlined />,
          label: '文档加载',
        },
        {
          key: '/function-debug/chunk',
          icon: <ScissorOutlined />,
          label: '文档分块',
        },
        {
          key: '/function-debug/parse',
          icon: <FileTextOutlined />,
          label: '文档解析',
        },
        {
          key: '/function-debug/embed',
          icon: <NodeIndexOutlined />,
          label: '文档嵌入',
        },
        {
          key: '/function-debug/vector-store',
          icon: <DatabaseOutlined />,
          label: '向量存储',
        },
        {
          key: '/function-debug/search',
          icon: <SearchOutlined />,
          label: '检索测试',
        },
      ],
    },
    {
      key: 'resource-manage',
      icon: <FolderOutlined />,
      label: '资源管理',
      children: [
        {
          key: '/resource/load-document',
          icon: <FileTextOutlined />,
          label: '加载文档管理',
        },
        {
          key: '/resource/chunk-document',
          icon: <ScissorOutlined />,
          label: '分块文档管理',
        },
        {
          key: '/resource/embedding-document',
          icon: <NodeIndexOutlined />,
          label: '嵌入文档管理',
        },
        {
          key: '/resource/vector-collection',
          icon: <DatabaseOutlined />,
          label: '向量集合管理',
        },
      ],
    },
    {
      key: 'config-manage',
      icon: <SettingOutlined />,
      label: '配置管理',
      children: [
        {
          key: '/config/loading-config',
          icon: <FolderOpenOutlined />,
          label: '文档加载配置',
        },
        {
          key: '/config/chunking-strategies',
          icon: <PartitionOutlined />,
          label: '文档分块配置',
        },
        {
          key: '/config/parsing-tools',
          icon: <ToolOutlined />,
          label: '文档解析配置',
        },
        {
          key: '/config/embedding-models',
          icon: <ApiOutlined />,
          label: '嵌入模型配置',
        },
        {
          key: '/config/rerank-models',
          icon: <ApiOutlined />,
          label: 'Rerank 模型配置',
        },
        {
          key: '/config/vector-databases',
          icon: <CloudServerOutlined />,
          label: '向量数据库配置',
        },
      ],
    },
  ];

  const handleMenuClick = ({ key }) => {
    navigate(key);
  };

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        theme="light"
        width={250}
      >
        <div
          style={{
            height: 64,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: collapsed ? 16 : 20,
            fontWeight: 'bold',
            color: '#1890ff',
            borderBottom: '1px solid #f0f0f0',
          }}
        >
          {collapsed ? 'RAG' : 'RAG Workbench'}
        </div>
        <Menu
          mode="inline"
          selectedKeys={[location.pathname]}
          defaultOpenKeys={['function-debug', 'config-manage']}
          items={menuItems}
          onClick={handleMenuClick}
          style={{ height: 'calc(100vh - 64px)', overflowY: 'auto' }}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            padding: '0 24px',
            background: colorBgContainer,
            borderBottom: '1px solid #f0f0f0',
            display: 'flex',
            alignItems: 'center',
          }}
        >
          <h2 style={{ margin: 0, fontSize: 18, fontWeight: 500 }}>
            RAG Workbench
          </h2>
        </Header>
        <Content
          style={{
            margin: '24px',
            padding: 24,
            minHeight: 280,
            background: colorBgContainer,
            borderRadius: 8,
          }}
        >
          {children}
        </Content>
      </Layout>
    </Layout>
  );
};

export default MainLayout;
