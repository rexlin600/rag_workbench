import { PartitionOutlined } from '@ant-design/icons';
import { Card, message, Space, Switch, Table, Tag, Typography } from 'antd';
import React, { useEffect, useState } from 'react';
import { configAPI } from '../../api';

const { Title } = Typography;

const ChunkingStrategyConfig = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await configAPI.getChunkingStrategies(true); // 包含已禁用的
      const strategies = res.chunking_strategies || [];
      
      // 转换为表格数据并排序
      const tableData = strategies.map((strategy) => ({
        key: strategy.name,
        name: strategy.name,
        display_name: strategy.display_name,
        description: strategy.description,
        parameters: strategy.parameters || [],
        enable: strategy.enable !== false,
      }));
      
      // 按名称排序
      tableData.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
      
      setData(tableData);
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleEnable = async (strategyName, enabled) => {
    try {
      const apiCall = enabled 
        ? configAPI.enableChunkingStrategy 
        : configAPI.disableChunkingStrategy;
      
      await apiCall({
        strategy_name: strategyName,
      });
      
      // 直接更新本地状态，不重新加载数据
      setData(prevData => 
        prevData.map(strategy => 
          strategy.name === strategyName 
            ? { ...strategy, enable: enabled }
            : strategy
        )
      );
      
      message.success(`${enabled ? '启用' : '禁用'}成功`);
    } catch (error) {
      message.error(`${enabled ? '启用' : '禁用'}失败: ${error.message}`);
    }
  };

  const columns = [
    {
      title: '策略名称',
      dataIndex: 'display_name',
      key: 'display_name',
      width: 150,
      sorter: (a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'),
      render: (text, record) => (
        <Space>
          <Tag color="blue">{text}</Tag>
          <span style={{ color: '#999', fontSize: 12 }}>
            ({record.name})
          </span>
        </Space>
      ),
    },
    {
      title: '描述',
      dataIndex: 'description',
      key: 'description',
    },
    {
      title: '参数配置',
      dataIndex: 'parameters',
      key: 'parameters',
      render: (parameters) => (
        <div>
          {parameters.map((param, idx) => {
            let defaultDisplay = param.default;
            if (Array.isArray(defaultDisplay)) {
              defaultDisplay = JSON.stringify(defaultDisplay);
            }
            return (
              <div key={idx} style={{ marginBottom: 4 }}>
                <Tag color="purple">{param.name}</Tag>
                <span style={{ fontSize: 12, color: '#666' }}>
                  {param.description}
                  {defaultDisplay !== undefined && ` (默认: ${defaultDisplay})`}
                  {param.min !== undefined && param.max !== undefined && (
                    <span style={{ color: '#999', marginLeft: 4 }}>
                      [范围: {param.min} - {param.max}]
                    </span>
                  )}
                  {param.type === 'array' && param.options && (
                    <span style={{ color: '#999', marginLeft: 4 }}>
                      (数组类型)
                    </span>
                  )}
                </span>
              </div>
            );
          })}
        </div>
      ),
    },
    {
      title: '状态',
      dataIndex: 'enable',
      key: 'enable',
      width: 100,
      render: (enable) => (
        <Tag color={enable ? 'success' : 'default'}>
          {enable ? '已启用' : '已禁用'}
        </Tag>
      ),
    },
    {
      title: '操作',
      key: 'action',
      width: 150,
      render: (_, record) => (
        <Switch
          checked={record.enable}
          onChange={(checked) => handleToggleEnable(record.name, checked)}
          checkedChildren="启用"
          unCheckedChildren="禁用"
        />
      ),
    },
  ];

  return (
    <div>
      <Title level={2}>
        <PartitionOutlined /> 文档分块配置
      </Title>
      <Card>
        <Table
          columns={columns}
          dataSource={data}
          loading={loading}
          pagination={false}
          size="middle"
        />
      </Card>
    </div>
  );
};

export default ChunkingStrategyConfig;
