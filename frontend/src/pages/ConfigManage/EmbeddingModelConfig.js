import { ApiOutlined } from '@ant-design/icons';
import { Card, Collapse, Space, Switch, Table, Tag, Typography, message } from 'antd';
import React, { useEffect, useState } from 'react';
import { configAPI } from '../../api';

const { Title } = Typography;
const { Panel } = Collapse;

const EmbeddingModelConfig = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await configAPI.getEmbeddingModels(null, true); // 包含已禁用的
      const providers = res.embedding_models || [];
      
      // 转换为数据并排序
      const tableData = providers.map((provider) => {
        const models = (provider.models || []).map((model) => ({
          key: `${provider.provider}-${model.name}`,
          name: model.name,
          display_name: model.display_name,
          description: model.description,
          dimensions: model.dimensions,
          max_input_length: model.max_input_length,
          enable: model.enable !== false,
        }));
        
        // 排序模型
        models.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
        
        return {
          key: provider.provider,
          provider: provider.provider,
          provider_display: provider.display_name,
          models: models,
          models_count: models.length,
          enable: provider.enable !== false,
        };
      });
      
      // 排序：按提供商名称
      tableData.sort((a, b) => a.provider_display.localeCompare(b.provider_display, 'zh-CN'));
      
      setData(tableData);
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleModel = async (provider, modelName, enabled) => {
    try {
      const apiCall = enabled 
        ? configAPI.enableEmbeddingModel 
        : configAPI.disableEmbeddingModel;
      
      await apiCall({
        provider: provider,
        model_name: modelName,
      });
      
      // 直接更新本地状态，不重新加载数据
      setData(prevData => 
        prevData.map(providerConfig => {
          if (providerConfig.provider === provider) {
            return {
              ...providerConfig,
              models: providerConfig.models.map(model => 
                model.name === modelName 
                  ? { ...model, enable: enabled }
                  : model
              ),
            };
          }
          return providerConfig;
        })
      );
      
      message.success(`${enabled ? '启用' : '禁用'}成功`);
    } catch (error) {
      message.error(`${enabled ? '启用' : '禁用'}失败: ${error.message}`);
    }
  };

  const modelColumns = [
    {
      title: '模型名称',
      dataIndex: 'display_name',
      key: 'display_name',
      width: 200,
      sorter: (a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'),
      render: (text, record) => (
        <Space>
          <Tag color="green">{text}</Tag>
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
      title: '向量维度',
      dataIndex: 'dimensions',
      key: 'dimensions',
      width: 120,
      sorter: (a, b) => a.dimensions - b.dimensions,
      render: (text) => <Tag color="orange">{text} 维</Tag>,
    },
    {
      title: '最大输入长度',
      dataIndex: 'max_input_length',
      key: 'max_input_length',
      width: 150,
      sorter: (a, b) => a.max_input_length - b.max_input_length,
      render: (text) => <Tag color="purple">{text}</Tag>,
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
      render: (_, record, provider) => (
        <Switch
          checked={record.enable}
          onChange={(checked) => handleToggleModel(provider, record.name, checked)}
          checkedChildren="启用"
          unCheckedChildren="禁用"
        />
      ),
    },
  ];

  return (
    <div>
      <Title level={2}>
        <ApiOutlined /> 嵌入模型配置
      </Title>
      <Card loading={loading}>
        <Collapse
          defaultActiveKey={[]}
          expandIconPosition="start"
        >
          {data.map((provider) => (
            <Panel
              key={provider.key}
              header={
                <Space>
                  <Tag color="blue" style={{ fontSize: 14, margin: 0 }}>
                    {provider.provider_display}
                  </Tag>
                  <span style={{ color: '#999', fontSize: 12 }}>
                    ({provider.provider})
                  </span>
                  <Tag color="purple">{provider.models_count} 个模型</Tag>
                  <Tag color={provider.enable ? 'success' : 'default'}>
                    {provider.enable ? '已启用' : '已禁用'}
                  </Tag>
                </Space>
              }
            >
              <Table
                columns={modelColumns.map(col => {
                  if (col.key === 'action') {
                    return {
                      ...col,
                      render: (_, record) => (
                        <Switch
                          checked={record.enable}
                          onChange={(checked) => handleToggleModel(provider.provider, record.name, checked)}
                          checkedChildren="启用"
                          unCheckedChildren="禁用"
                        />
                      ),
                    };
                  }
                  return col;
                })}
                dataSource={provider.models}
                pagination={false}
                size="small"
                rowKey="key"
              />
            </Panel>
          ))}
        </Collapse>
      </Card>
    </div>
  );
};

export default EmbeddingModelConfig;
