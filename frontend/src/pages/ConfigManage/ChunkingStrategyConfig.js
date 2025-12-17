import { CheckCircleOutlined, CloseCircleOutlined, PartitionOutlined } from '@ant-design/icons';
import {
    Card,
    Layout,
    message,
    Space,
    Switch,
    Tag,
    Tree,
    Typography
} from 'antd';
import React, { useEffect, useMemo, useState } from 'react';
import { configAPI, manageAPI } from '../../api';

const { Title, Text } = Typography;
const { Sider, Content } = Layout;

// Category 标签映射和显示名称（常量，移到组件外部避免每次渲染重新创建）
const categoryLabels = {
  basic: '基础策略',
  precise_control: '精确控制策略',
  experimental: '实验性策略',
};

// Category 顺序（按照配置文件中的顺序，常量，移到组件外部避免每次渲染重新创建）
const categoryOrder = ['basic', 'precise_control', 'experimental'];

const ChunkingStrategyConfig = () => {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedStrategy, setSelectedStrategy] = useState(null);
  const [expandedKeys, setExpandedKeys] = useState([]);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      // 优先从数据库读取配置
      try {
        const res = await manageAPI.getStrategiesByCategory(true); // 包含已禁用的
        if (res?.success && res?.data?.chunking_strategies) {
          const strategies = res.data.chunking_strategies;
          
          // 转换为表格数据，支持新格式（id）和旧格式（name）的兼容
          // 保持配置文件中的原始顺序，不进行排序
          const tableData = strategies.map((strategy, index) => ({
            key: strategy.id || strategy.name, // 优先使用 id，向后兼容 name
            id: strategy.id || strategy.name,
            name: strategy.name || strategy.id, // 保留 name 字段用于向后兼容
            display_name: strategy.display_name,
            description: strategy.description,
            category: strategy.category || 'general', // 默认 category
            use_cases: strategy.use_cases || [],
            parameters: strategy.parameters || [],
            enable: strategy.enable !== false,
            originalIndex: index, // 保存原始索引，用于保持顺序
          }));
          
          setData(tableData);
          
          // 默认选中第一个策略
          if (tableData.length > 0) {
            setSelectedStrategy(tableData[0].id);
          }
          return;
        }
      } catch (dbError) {
        console.warn('从数据库读取配置失败，回退到 YAML:', dbError);
      }
      
      // 回退到 YAML 配置
      const res = await configAPI.getChunkingStrategies(true);
      const strategies = res.chunking_strategies || [];
      
      // 转换为表格数据，支持新格式（id）和旧格式（name）的兼容
      // 保持配置文件中的原始顺序，不进行排序
      const tableData = strategies.map((strategy, index) => ({
        key: strategy.id || strategy.name, // 优先使用 id，向后兼容 name
        id: strategy.id || strategy.name,
        name: strategy.name || strategy.id, // 保留 name 字段用于向后兼容
        display_name: strategy.display_name,
        description: strategy.description,
        category: strategy.category || 'general', // 默认 category
        use_cases: strategy.use_cases || [],
        parameters: strategy.parameters || [],
        enable: strategy.enable !== false,
        originalIndex: index, // 保存原始索引，用于保持顺序
      }));
      
      setData(tableData);
      
      // 默认选中第一个策略
      if (tableData.length > 0) {
        setSelectedStrategy(tableData[0].id);
      }
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  // 当数据变化时，更新选中项
  useEffect(() => {
    if (!selectedStrategy && data.length > 0) {
      setSelectedStrategy(data[0].id);
    }
  }, [data, selectedStrategy]);

  // 按 category 分组策略，保持配置顺序
  const strategyCategories = useMemo(() => {
    const categories = {};
    
    // 按照配置文件的顺序遍历策略
    data.forEach(strategy => {
      const category = strategy.category || 'general';
      if (!categories[category]) {
        categories[category] = [];
      }
      categories[category].push(strategy);
    });
    
    // 按照 categoryOrder 的顺序返回分类
    return categoryOrder
      .filter(cat => categories[cat] && categories[cat].length > 0)
      .map(cat => ({
        category: cat,
        strategies: categories[cat], // 已经保持原始顺序
      }));
  }, [data, categoryOrder]);

  // 构建策略分类树数据
  const strategyTreeData = useMemo(() => {
    if (!strategyCategories) return [];
    
    return strategyCategories.map(category => ({
      title: (
        <Space>
          <span>{categoryLabels[category.category] || category.category}</span>
          <Tag color="blue" style={{ margin: 0 }}>{category.strategies.length}</Tag>
        </Space>
      ),
      key: `strategy-category-${category.category}`,
      children: category.strategies.map(strategy => {
        const isEnabled = strategy.enable !== false;
        return {
          title: (
            <Space>
              {isEnabled ? (
                <CheckCircleOutlined style={{ color: '#52c41a', fontSize: 14 }} />
              ) : (
                <CloseCircleOutlined style={{ color: '#d9d9d9', fontSize: 14 }} />
              )}
              <span>{strategy.display_name}</span>
            </Space>
          ),
          key: `strategy-${strategy.id}`,
          strategyId: strategy.id,
        };
      }),
    }));
  }, [strategyCategories, categoryLabels]);

  const handleToggleEnable = async (strategyId, enabled) => {
    try {
      // 使用新的管理 API
      await manageAPI.toggleStrategy(strategyId, enabled);
      
      // 重新加载数据
      await loadData();
      
      message.success(`${enabled ? '启用' : '禁用'}成功`);
    } catch (error) {
      message.error(`${enabled ? '启用' : '禁用'}失败: ${error.message || error}`);
    }
  };

  // 渲染参数配置
  const renderParameters = (parameters) => {
    if (!parameters || parameters.length === 0) {
      return <Text type="secondary" style={{ fontSize: 12 }}>无参数</Text>;
    }
    return (
      <div>
        {parameters.map((param, idx) => {
          let defaultDisplay = param.default;
          if (Array.isArray(defaultDisplay)) {
            defaultDisplay = JSON.stringify(defaultDisplay);
          } else if (typeof defaultDisplay === 'boolean') {
            defaultDisplay = defaultDisplay ? '是' : '否';
          } else if (defaultDisplay === null || defaultDisplay === undefined) {
            defaultDisplay = '未设置';
          }
          
          // 处理 options（可能是对象数组，包含 value 和 label）
          let optionsDisplay = '';
          if (param.options) {
            if (Array.isArray(param.options) && param.options.length > 0) {
              if (typeof param.options[0] === 'object' && param.options[0].value !== undefined) {
                // 新格式：[{value: ..., label: ...}]
                optionsDisplay = ` (可选值: ${param.options.map(opt => opt.label || opt.value).join('、')})`;
              } else {
                // 旧格式：简单数组
                optionsDisplay = ` (可选值: ${param.options.join('、')})`;
              }
            }
          }
          
          return (
            <div key={idx} style={{ marginBottom: 8, padding: '8px', backgroundColor: '#fafafa', borderRadius: '4px' }}>
              <Space>
                <Tag color="purple">{param.name}</Tag>
                <Tag color="default" style={{ fontSize: 11 }}>
                  {param.type}
                </Tag>
              </Space>
              <div style={{ fontSize: 12, color: '#666', marginTop: 4 }}>
                {param.description}
                {defaultDisplay !== undefined && defaultDisplay !== '未设置' && (
                  <span style={{ color: '#999', marginLeft: 4 }}>
                    (默认: {defaultDisplay})
                  </span>
                )}
                {param.min !== undefined && param.max !== undefined && (
                  <span style={{ color: '#999', marginLeft: 4 }}>
                    [范围: {param.min} - {param.max}]
                  </span>
                )}
                {optionsDisplay && (
                  <span style={{ color: '#999', marginLeft: 4 }}>
                    {optionsDisplay}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  // 渲染策略详情视图
  const renderStrategyView = () => {
    const selectedStrategyData = data.find(s => s.id === selectedStrategy);
    
    if (!selectedStrategyData) {
      return (
        <Card>
          <Text type="secondary">请从左侧选择策略</Text>
        </Card>
      );
    }

    return (
      <Layout style={{ minHeight: 'calc(100vh - 200px)' }}>
        <Sider 
          width={280} 
          style={{ 
            background: '#fafafa', 
            borderRight: '1px solid #e8e8e8',
            boxShadow: '2px 0 8px rgba(0,0,0,0.06)'
          }}
        >
          <div style={{ 
            padding: '16px 20px', 
            borderBottom: '1px solid #e8e8e8',
            background: '#fff',
            fontWeight: 600,
            fontSize: 15
          }}>
            <Space>
              <PartitionOutlined style={{ color: '#1890ff' }} />
              <span>策略分类</span>
            </Space>
          </div>
          <div style={{ padding: '12px', maxHeight: 'calc(100vh - 300px)', overflowY: 'auto' }}>
            <Tree
              selectedKeys={selectedStrategy ? [`strategy-${selectedStrategy}`] : []}
              expandedKeys={expandedKeys}
              onExpand={setExpandedKeys}
              onSelect={(keys, info) => {
                const key = keys[0];
                if (!key) return;
                
                // 如果点击的是分类项，切换展开状态
                if (key.startsWith('strategy-category-')) {
                  const categoryKey = key;
                  if (expandedKeys.includes(categoryKey)) {
                    setExpandedKeys(expandedKeys.filter(k => k !== categoryKey));
                  } else {
                    setExpandedKeys([...expandedKeys, categoryKey]);
                  }
                } else if (key.startsWith('strategy-')) {
                  setSelectedStrategy(key.replace('strategy-', ''));
                }
              }}
              treeData={strategyTreeData}
              blockNode
              style={{
                background: 'transparent',
              }}
              titleRender={(nodeData) => {
                return (
                  <span style={{ 
                    padding: '4px 8px',
                    borderRadius: '4px',
                    display: 'inline-block',
                    transition: 'all 0.2s',
                    cursor: 'pointer',
                    ...(selectedStrategy === nodeData.strategyId ? {
                      background: '#e6f7ff',
                      color: '#1890ff',
                      fontWeight: 500
                    } : {})
                  }}>
                    {nodeData.title}
                  </span>
                );
              }}
            />
          </div>
        </Sider>
        <Content style={{ padding: '24px', background: '#fff' }}>
          <div>
            <Title level={3} style={{ marginBottom: 16 }}>
              {selectedStrategyData.display_name}
            </Title>
            
            <Space direction="vertical" size="middle" style={{ width: '100%', marginBottom: 24 }}>
              <Space>
                <Text strong>状态: </Text>
                <Switch
                  checked={selectedStrategyData.enable !== false}
                  onChange={(checked) => handleToggleEnable(selectedStrategyData.id, checked)}
                  checkedChildren="已启用"
                  unCheckedChildren="已禁用"
                />
                {selectedStrategyData.enable !== false ? (
                  <Tag icon={<CheckCircleOutlined />} color="success">已启用</Tag>
                ) : (
                  <Tag icon={<CloseCircleOutlined />}>已禁用</Tag>
                )}
              </Space>
              
              <Space>
                <Text strong>分类: </Text>
                <Tag>{categoryLabels[selectedStrategyData.category] || selectedStrategyData.category}</Tag>
              </Space>
              
              <Space>
                <Text strong>策略ID: </Text>
                <Tag>{selectedStrategyData.id}</Tag>
              </Space>
              
              {selectedStrategyData.description && (
                <div>
                  <Text strong>描述: </Text>
                  <Text type="secondary">{selectedStrategyData.description}</Text>
                </div>
              )}
              
              {selectedStrategyData.use_cases && selectedStrategyData.use_cases.length > 0 && (
                <div>
                  <Text strong>适用场景: </Text>
                  <Space wrap>
                    {selectedStrategyData.use_cases.map((useCase, idx) => (
                      <Tag key={idx} color="blue">{useCase}</Tag>
                    ))}
                  </Space>
                </div>
              )}
            </Space>

            <Card title="参数配置" style={{ marginTop: 24 }}>
              {renderParameters(selectedStrategyData.parameters)}
            </Card>
          </div>
        </Content>
      </Layout>
    );
  };

  if (loading && data.length === 0) {
    return (
      <div>
        <Title level={2}>
          <PartitionOutlined /> 文档分块配置
        </Title>
        <Card loading={loading}>
          <Text>加载中...</Text>
        </Card>
      </div>
    );
  }

  return (
    <div>
      <div style={{ marginBottom: 16 }}>
        <Title level={2} style={{ margin: 0 }}>
          <PartitionOutlined /> 文档分块配置
        </Title>
      </div>
      <Card loading={loading} style={{ padding: 0 }}>
        {renderStrategyView()}
      </Card>
    </div>
  );
};

export default ChunkingStrategyConfig;
