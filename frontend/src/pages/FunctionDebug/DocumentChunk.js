import { ScissorOutlined } from '@ant-design/icons';
import {
    Button,
    Card,
    Checkbox,
    Col,
    Descriptions,
    Empty,
    InputNumber,
    message,
    Row,
    Select,
    Space,
    Tabs,
    Tag,
    Typography
} from 'antd';
import React, { useEffect, useState } from 'react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/cjs/styles/prism';
import { configAPI, functionAPI } from '../../api';

const { Title, Text } = Typography;
const { Option } = Select;

const DocumentChunk = () => {
  const [loadedFiles, setLoadedFiles] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [strategies, setStrategies] = useState([]);
  const [selectedStrategy, setSelectedStrategy] = useState(null);
  const [strategyParams, setStrategyParams] = useState({});
  const [loading, setLoading] = useState(false);
  const [chunkResult, setChunkResult] = useState(null);

  // 获取已加载的文件列表（通过后端API）
  useEffect(() => {
    const loadFiles = async () => {
      try {
        // 获取所有文件，使用较大的page_size来获取所有文件
        // 后端接口：GET /api/load/files?page=1&page_size=1000
        const res = await functionAPI.getLoadedFiles(1, 1000);
        if (res.success) {
          setLoadedFiles(res.files || []);
          if (res.files && res.files.length === 0) {
            message.info('暂无已加载的文档文件');
          }
        } else {
          message.error('获取文件列表失败');
        }
      } catch (error) {
        console.error('加载文件列表失败:', error);
        message.error('加载文件列表失败: ' + (error.message || '未知错误'));
        setLoadedFiles([]);
      }
    };
    loadFiles();
  }, []);

  // 获取分块策略
  useEffect(() => {
    configAPI.getChunkingStrategies().then((res) => {
      setStrategies(res.chunking_strategies || []);
    });
  }, []);

  // 当选择策略时，初始化参数
  useEffect(() => {
    if (selectedStrategy) {
      const strategy = strategies.find((s) => s.name === selectedStrategy);
      if (strategy) {
        const params = {};
        strategy.parameters?.forEach((param) => {
          // 处理默认值：如果是数组，需要深拷贝
          if (param.type === 'array' && Array.isArray(param.default)) {
            params[param.name] = [...param.default];
          } else {
            params[param.name] = param.default;
          }
        });
        setStrategyParams(params);
      }
    }
  }, [selectedStrategy, strategies]);

  const handleChunk = async () => {
    if (!selectedFile || !selectedStrategy) {
      message.warning('请选择文件和分块策略');
      return;
    }

    setLoading(true);
    try {
      // selectedFile 是从后端API返回的 file_path，由后端管理文件路径
      const chunkRes = await functionAPI.chunkDocument({
        file_path: selectedFile, // 使用后端返回的完整文件路径
        strategy_name: selectedStrategy,
        parameters: strategyParams,
      });

      if (chunkRes.success) {
        setChunkResult(chunkRes.data);
        message.success('文档分块成功！');
      } else {
        throw new Error('分块失败');
      }
    } catch (error) {
      message.error(`分块失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const selectedStrategyObj = strategies.find((s) => s.name === selectedStrategy);
  const selectedFileInfo = loadedFiles.find(f => f.file_path === selectedFile);

  return (
    <div>
      <Title level={2}>
        <ScissorOutlined /> 文档分块
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        对已加载的文档进行分块处理，会保存分块后的文档～
      </Text>

      <Row gutter={[24, 24]}>
        {/* 左侧：配置区域 */}
        <Col xs={24} lg={10}>
          <Card 
            title="文件与配置" 
            style={{ height: '100%' }}
            headStyle={{ padding: '12px 20px' }}
            bodyStyle={{ padding: '16px 20px' }}
          >
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              {/* 选择已加载的文档 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  选择已加载的文档
                </Text>
                <Select
                  style={{ width: '100%' }}
                  placeholder="请选择文档"
                  value={selectedFile}
                  onChange={setSelectedFile}
                  showSearch
                  size="middle"
                  optionFilterProp="children"
                  filterOption={(input, option) =>
                    (option?.children || '').toString().toLowerCase().includes(input.toLowerCase())
                  }
                >
                  {loadedFiles.map((file) => (
                    <Option key={file.file_path} value={file.file_path}>
                      {file.file_name}
                    </Option>
                  ))}
                </Select>
                {selectedFileInfo && (
                  <div style={{ 
                    marginTop: 8,
                    padding: '8px 12px',
                    backgroundColor: '#f6ffed',
                    border: '1px solid #b7eb8f',
                    borderRadius: '6px',
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '6px',
                    alignItems: 'center',
                  }}>
                    <Tag color="green" style={{ margin: 0 }}>{selectedFileInfo.file_name}</Tag>
                    {selectedFileInfo.file_size && (
                      <Tag color="blue" style={{ margin: 0 }}>
                        {(selectedFileInfo.file_size / 1024).toFixed(2)} KB
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.file_type && (
                      <Tag color="cyan" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.file_type}
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.loader_type && (
                      <Tag color="purple" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.loader_type}
                      </Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 选择分块策略和执行分块按钮 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  分块策略
                </Text>
                <Row gutter={8} align="middle">
                  <Col flex="auto">
                    <Select
                      style={{ width: '100%' }}
                      placeholder="请选择分块策略"
                      value={selectedStrategy}
                      onChange={setSelectedStrategy}
                      disabled={!selectedFile}
                      size="middle"
                    >
                      {strategies.map((strategy) => (
                        <Option key={strategy.name} value={strategy.name}>
                          {strategy.display_name}
                        </Option>
                      ))}
                    </Select>
                  </Col>
                  <Col flex="none">
                    <Button
                      type="primary"
                      size="middle"
                      onClick={handleChunk}
                      loading={loading}
                      disabled={!selectedFile || !selectedStrategy}
                    >
                      {loading ? '分块中...' : '执行分块'}
                    </Button>
                  </Col>
                </Row>
                {selectedStrategyObj && (
                  <div style={{ 
                    marginTop: 8,
                    padding: '8px 12px',
                    backgroundColor: '#fafafa',
                    borderRadius: '6px',
                    border: '1px solid #e8e8e8',
                  }}>
                    <Space direction="vertical" size="small" style={{ width: '100%' }}>
                      <div>
                        <Tag color="blue" style={{ margin: 0, fontSize: '11px' }}>
                          {selectedStrategyObj.display_name}
                        </Tag>
                        {selectedStrategyObj.description && (
                          <Text type="secondary" style={{ fontSize: 11, marginLeft: 8 }}>
                            {selectedStrategyObj.description}
                          </Text>
                        )}
                      </div>
                    </Space>
                  </div>
                )}
              </div>

              {/* 配置分块参数 */}
              {selectedStrategyObj && selectedStrategyObj.parameters && selectedStrategyObj.parameters.length > 0 && (
                <div>
                  <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                    分块参数
                  </Text>
                  <Space direction="vertical" style={{ width: '100%' }} size="small">
                    {selectedStrategyObj.parameters.map((param) => (
                      <div key={param.name}>
                        <div style={{ marginBottom: 4 }}>
                          <Text strong style={{ fontSize: 12 }}>{param.name}</Text>
                          {param.description && (
                            <Text type="secondary" style={{ marginLeft: 6, fontSize: 11 }}>
                              {param.description}
                            </Text>
                          )}
                          {param.min !== undefined && param.max !== undefined && (
                            <Text type="secondary" style={{ marginLeft: 6, fontSize: 11 }}>
                              ({param.min}-{param.max})
                            </Text>
                          )}
                        </div>
                        {param.type === 'integer' ? (
                          <InputNumber
                            style={{ width: '100%' }}
                            value={strategyParams[param.name]}
                            onChange={(value) =>
                              setStrategyParams({
                                ...strategyParams,
                                [param.name]: value,
                              })
                            }
                            min={param.min}
                            max={param.max}
                            placeholder={`默认: ${param.default}`}
                            size="small"
                          />
                        ) : param.type === 'float' ? (
                          <InputNumber
                            style={{ width: '100%' }}
                            value={strategyParams[param.name]}
                            onChange={(value) =>
                              setStrategyParams({
                                ...strategyParams,
                                [param.name]: value,
                              })
                            }
                            min={param.min}
                            max={param.max}
                            step={0.1}
                            placeholder={`默认: ${param.default}`}
                            size="small"
                          />
                        ) : param.type === 'array' ? (
                          <div>
                            {param.name === 'title_levels' && param.options ? (
                              <Checkbox.Group
                                value={strategyParams[param.name] || []}
                                onChange={(checkedValues) =>
                                  setStrategyParams({
                                    ...strategyParams,
                                    [param.name]: checkedValues,
                                  })
                                }
                                options={param.options.map(opt => ({
                                  label: `标题 ${opt} 级`,
                                  value: opt,
                                }))}
                              />
                            ) : param.name === 'separators' && param.options ? (
                              <Select
                                style={{ width: '100%' }}
                                value={JSON.stringify(strategyParams[param.name])}
                                onChange={(value) =>
                                  setStrategyParams({
                                    ...strategyParams,
                                    [param.name]: JSON.parse(value),
                                  })
                                }
                                placeholder="选择分隔符配置"
                                size="small"
                              >
                                {param.options.map((option, idx) => {
                                  const optionStr = JSON.stringify(option);
                                  const optionLabel = option.map(sep => {
                                    if (sep === '\n\n') return '段落';
                                    if (sep === '\n') return '换行';
                                    if (sep === ' ') return '空格';
                                    if (sep === '') return '字符';
                                    if (sep === '. ') return '句号';
                                    return sep;
                                  }).join(' > ');
                                  return (
                                    <Option key={idx} value={optionStr}>
                                      {optionLabel}
                                    </Option>
                                  );
                                })}
                              </Select>
                            ) : (
                              <Text type="secondary">数组类型参数（待实现）</Text>
                            )}
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </Space>
                </div>
              )}
            </Space>
          </Card>
        </Col>

        {/* 右侧：分块结果区域 */}
        <Col xs={24} lg={14}>
          <Card 
            title={
              <Space>
                <ScissorOutlined />
                <Text strong>分块结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {chunkResult ? (
              <Tabs
                items={[
                  {
                    key: 'metadata',
                    label: '元数据',
                    children: (
                      <Descriptions bordered column={2}>
                        <Descriptions.Item label="文件名">
                          {chunkResult.metadata?.filename}
                        </Descriptions.Item>
                        <Descriptions.Item label="分块策略">
                          <Tag color="blue">{chunkResult.metadata?.chunking_strategy || selectedStrategy}</Tag>
                        </Descriptions.Item>
                        <Descriptions.Item label="分块数量">
                          <Tag color="green">{chunkResult.chunks?.length || 0}</Tag>
                        </Descriptions.Item>
                        <Descriptions.Item label="时间戳">
                          {chunkResult.metadata?.timestamp || new Date().toISOString()}
                        </Descriptions.Item>
                      </Descriptions>
                    ),
                  },
                  {
                    key: 'chunks',
                    label: '分块预览',
                    children: (
                      <div>
                        <div style={{ marginBottom: 16 }}>
                          <Text strong>共 {chunkResult.chunks?.length || 0} 个分块</Text>
                        </div>
                        <SyntaxHighlighter
                          language="json"
                          style={vscDarkPlus}
                          customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                        >
                          {JSON.stringify(
                            chunkResult.chunks?.slice(0, 10),
                            null,
                            2
                          )}
                        </SyntaxHighlighter>
                      </div>
                    ),
                  },
                  {
                    key: 'raw',
                    label: '原始数据',
                    children: (
                      <SyntaxHighlighter
                        language="json"
                        style={vscDarkPlus}
                        customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                      >
                        {JSON.stringify(chunkResult, null, 2)}
                      </SyntaxHighlighter>
                    ),
                  },
                ]}
              />
            ) : (
              <Empty 
                description={
                  <Space direction="vertical">
                    <Text type="secondary">暂无分块结果</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      请选择文档和分块策略后点击"执行分块"
                    </Text>
                  </Space>
                }
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default DocumentChunk;
