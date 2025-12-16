import { NodeIndexOutlined } from '@ant-design/icons';
import {
    Alert,
    Button,
    Card,
    Col,
    Descriptions,
    Empty,
    message,
    Row,
    Select,
    Space,
    Tabs,
    Tag,
    Typography,
} from 'antd';
import React, { useEffect, useState } from 'react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/cjs/styles/prism';
import { configAPI, functionAPI } from '../../api';

const { Title, Text } = Typography;
const { Option } = Select;

const DocumentEmbed = () => {
  const [chunkFiles, setChunkFiles] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [providers, setProviders] = useState([]);
  const [selectedProvider, setSelectedProvider] = useState(null);
  const [models, setModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState(null);
  const [loading, setLoading] = useState(false);
  const [embedResult, setEmbedResult] = useState(null);

  // 获取分块文档列表
  useEffect(() => {
    const loadChunkFiles = async () => {
      try {
        // 获取所有分块文件，使用较大的page_size来获取所有文件
        const res = await functionAPI.getChunkFiles(1, 1000);
        if (res.success) {
          setChunkFiles(res.files || []);
          if (res.files && res.files.length === 0) {
            message.info('暂无已分块的文档文件');
          }
        } else {
          message.error('获取分块文档列表失败');
        }
      } catch (error) {
        console.error('加载分块文档列表失败:', error);
        message.error('加载分块文档列表失败: ' + (error.message || '未知错误'));
        setChunkFiles([]);
      }
    };
    loadChunkFiles();
  }, []);

  // 获取嵌入模型提供商
  useEffect(() => {
    configAPI.getEmbeddingModels().then((res) => {
      const embeddingModels = res.embedding_models || [];
      // 按 display_name 排序，与嵌入模型配置页面保持一致
      embeddingModels.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
      setProviders(embeddingModels);
    });
  }, []);

  // 当选择提供商时，更新模型列表
  useEffect(() => {
    if (selectedProvider) {
      const provider = providers.find((p) => p.provider === selectedProvider);
      if (provider) {
        setModels(provider.models || []);
      }
      setSelectedModel(null);
    }
  }, [selectedProvider, providers]);

  const handleGenerate = async () => {
    if (!selectedFile || !selectedProvider || !selectedModel) {
      message.warning('请完成所有必填项：分块文档、提供商、模型');
      return;
    }

    setLoading(true);
    setEmbedResult(null);
    
    try {
      // TODO: 调用嵌入接口
      // const embedRes = await functionAPI.generateEmbedding({
      //   file_path: selectedFile,
      //   provider: selectedProvider,
      //   model_name: selectedModel,
      // });

      // 模拟嵌入结果（缺省模式/预览模式）
      await new Promise(resolve => setTimeout(resolve, 1500));
      
      const currentTime = new Date().toISOString();
      const selectedModelObj = models.find((m) => m.name === selectedModel);
      const selectedFileInfo = chunkFiles.find(f => f.file_path === selectedFile);
      
      // 生成模拟的嵌入向量数据
      const mockEmbeddings = [];
      const chunkCount = selectedFileInfo?.metadata?.total_chunks || 5;
      
      for (let i = 0; i < Math.min(chunkCount, 10); i++) {
        // 生成随机向量（模拟）
        const vector = Array.from({ length: selectedModelObj?.dimensions || 1536 }, () => 
          (Math.random() * 2 - 1).toFixed(6)
        );
        
        mockEmbeddings.push({
          text: `这是第 ${i + 1} 个分块的文本内容预览。实际嵌入功能待实现，当前为预览模式。`,
          vector: vector,
          chunk_id: i + 1,
        });
      }
      
      const mockResult = {
        metadata: {
          filename: selectedFileInfo?.file_name || 'unknown',
          provider: selectedProvider,
          model_name: selectedModel,
          dimensions: selectedModelObj?.dimensions || 1536,
          timestamp: currentTime,
        },
        embeddings: mockEmbeddings,
        // 预览模式下，文件路径将由后端返回，这里仅用于显示
        file_path: `${selectedFileInfo?.file_name?.replace('.json', '') || 'embedding'}_${selectedProvider}_${Date.now()}.json`,
      };

      setEmbedResult(mockResult);
      message.success('嵌入向量生成完成（预览模式）');
    } catch (error) {
      message.error(`生成失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const selectedModelObj = models.find((m) => m.name === selectedModel);
  const selectedFileInfo = chunkFiles.find(f => f.file_path === selectedFile);

  return (
    <div>
      <Title level={2}>
        <NodeIndexOutlined /> 文档嵌入
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        对已分块的文档进行嵌入向量生成，会保存嵌入后的文档～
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
              {/* 选择分块文档 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  选择分块文档
                </Text>
                <Select
                  style={{ width: '100%' }}
                  placeholder="请选择分块文档"
                  value={selectedFile}
                  onChange={setSelectedFile}
                  showSearch
                  size="middle"
                  optionFilterProp="children"
                  filterOption={(input, option) =>
                    (option?.children || '').toString().toLowerCase().includes(input.toLowerCase())
                  }
                >
                  {chunkFiles.map((file) => (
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
                    {selectedFileInfo.metadata?.chunking_strategy && (
                      <Tag color="purple" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.chunking_strategy}
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.total_chunks && (
                      <Tag color="cyan" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.total_chunks} 块
                      </Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 选择嵌入提供商和模型 - 横向布局 */}
              <Row gutter={[12, 12]}>
                <Col span={12}>
                  <div>
                    <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                      嵌入提供商
                    </Text>
                    <Select
                      style={{ width: '100%' }}
                      placeholder="选择提供商"
                      value={selectedProvider}
                      onChange={setSelectedProvider}
                      disabled={!selectedFile}
                      size="middle"
                    >
                      {providers.map((provider) => (
                        <Option key={provider.provider} value={provider.provider}>
                          {provider.display_name}
                        </Option>
                      ))}
                    </Select>
                  </div>
                </Col>
                <Col span={12}>
                  {selectedProvider && models.length > 0 && (
                    <div>
                      <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                        嵌入模型
                      </Text>
                      <Select
                        style={{ width: '100%' }}
                        placeholder="选择模型"
                        value={selectedModel}
                        onChange={setSelectedModel}
                        size="middle"
                      >
                        {models.map((model) => (
                          <Option key={model.name} value={model.name}>
                            {model.display_name} ({model.dimensions}维)
                          </Option>
                        ))}
                      </Select>
                    </div>
                  )}
                </Col>
              </Row>

              {/* 模型信息 */}
              {selectedModelObj && (
                <div style={{ 
                  padding: '8px 12px',
                  backgroundColor: '#fafafa',
                  borderRadius: '6px',
                  border: '1px solid #e8e8e8',
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: '6px',
                  alignItems: 'center',
                }}>
                  <Tag color="blue" style={{ margin: 0, fontSize: '11px' }}>
                    {selectedModelObj.display_name}
                  </Tag>
                  <Tag color="green" style={{ margin: 0, fontSize: '11px' }}>
                    {selectedModelObj.dimensions}维
                  </Tag>
                  {selectedModelObj.max_input_length && (
                    <Tag color="orange" style={{ margin: 0, fontSize: '11px' }}>
                      最大长度: {selectedModelObj.max_input_length}
                    </Tag>
                  )}
                </div>
              )}

              {/* 生成嵌入按钮 */}
              <div>
                <Button
                  type="primary"
                  size="middle"
                  onClick={handleGenerate}
                  loading={loading}
                  disabled={!selectedFile || !selectedProvider || !selectedModel}
                  block
                  style={{
                    height: '40px',
                    fontSize: '15px',
                    fontWeight: 600,
                    borderRadius: '6px',
                  }}
                >
                  {loading ? '生成中...' : '生成嵌入'}
                </Button>
              </div>
            </Space>
          </Card>
        </Col>

        {/* 右侧：嵌入结果区域 */}
        <Col xs={24} lg={14}>
          <Card 
            title={
              <Space>
                <NodeIndexOutlined />
                <Text strong>嵌入结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {embedResult ? (
              <Space direction="vertical" size="large" style={{ width: '100%' }}>
                {/* 缺省提示 */}
                <Alert
                  message="预览模式"
                  description="文档嵌入功能正在开发中，当前显示的是预览数据。实际嵌入功能待实现。"
                  type="info"
                  showIcon
                />
                
                <Tabs
                  items={[
                    {
                      key: 'metadata',
                      label: '元数据',
                      children: (
                        <Descriptions bordered column={2}>
                          <Descriptions.Item label="文件名">
                            {embedResult.metadata?.filename}
                          </Descriptions.Item>
                          <Descriptions.Item label="提供商">
                            <Tag color="blue">{embedResult.metadata?.provider}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="模型">
                            <Tag color="purple">{embedResult.metadata?.model_name}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="向量维度">
                            <Tag color="green">{embedResult.metadata?.dimensions}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="向量数量">
                            <Tag color="orange">{embedResult.embeddings?.length || 0}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="保存路径">
                            <Text code style={{ fontSize: 12 }}>{embedResult.file_path}</Text>
                          </Descriptions.Item>
                        </Descriptions>
                      ),
                    },
                    {
                      key: 'preview',
                      label: '嵌入预览',
                      children: (
                        <div>
                          <div style={{ marginBottom: 16 }}>
                            <Text strong>共 {embedResult.embeddings?.length || 0} 个嵌入向量</Text>
                          </div>
                          <div style={{ marginBottom: 8 }}>
                            <Text type="secondary">前3个向量的前10维（预览）：</Text>
                          </div>
                          <SyntaxHighlighter
                            language="json"
                            style={vscDarkPlus}
                            customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                          >
                            {JSON.stringify(
                              embedResult.embeddings?.slice(0, 3).map((emb) => ({
                                chunk_id: emb.chunk_id,
                                text: emb.text,
                                vector: emb.vector?.slice(0, 10),
                              })),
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
                        <div style={{ fontSize: 12 }}>
                          <div style={{ marginBottom: 8, color: '#999' }}>
                            注意：完整向量数据较大，此处仅显示元数据和前2个向量
                          </div>
                          <SyntaxHighlighter
                            language="json"
                            style={vscDarkPlus}
                            customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                          >
                            {JSON.stringify(
                              {
                                ...embedResult,
                                embeddings: embedResult.embeddings?.slice(0, 2),
                              },
                              null,
                              2
                            )}
                          </SyntaxHighlighter>
                        </div>
                      ),
                    },
                  ]}
                />
              </Space>
            ) : (
              <Empty 
                description="请选择分块文档、嵌入提供商和模型，然后点击生成嵌入"
                image={Empty.PRESENTED_IMAGE_SIMPLE}
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default DocumentEmbed;
