import {
  DatabaseOutlined,
  FileTextOutlined,
  RocketOutlined,
  SearchOutlined,
  SettingOutlined
} from '@ant-design/icons';
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Input,
  InputNumber,
  message,
  Row,
  Select,
  Slider,
  Space,
  Switch,
  Tabs,
  Tag,
  Typography
} from 'antd';
import React, { useEffect, useState } from 'react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/cjs/styles/prism';
import { configAPI, functionAPI } from '../../api';

const { Title, Text } = Typography;
const { TextArea } = Input;
const { Option } = Select;

const SimilaritySearch = () => {
  const [embeddingFiles, setEmbeddingFiles] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [query, setQuery] = useState('');
  const [topK, setTopK] = useState(3);
  const [similarityThreshold, setSimilarityThreshold] = useState(0.7);
  const [rerankEnabled, setRerankEnabled] = useState(false);
  const [rerankProvider, setRerankProvider] = useState(null);
  const [rerankModel, setRerankModel] = useState(null);
  const [minChunkSize, setMinChunkSize] = useState(100);
  const [loading, setLoading] = useState(false);
  const [searchResult, setSearchResult] = useState(null);
  const [rerankProviders, setRerankProviders] = useState([]);

  // 获取已生成的嵌入文件列表
  useEffect(() => {
    const loadFiles = async () => {
      try {
        const res = await functionAPI.getEmbeddingFiles(1, 1000);
        if (res.success) {
          setEmbeddingFiles(res.files || []);
          if (res.files && res.files.length === 0) {
            message.info('暂无嵌入文档文件');
          }
        } else {
          message.error('获取嵌入文档列表失败');
        }
      } catch (error) {
        console.error('加载嵌入文档列表失败:', error);
        message.error('加载嵌入文档列表失败: ' + (error.message || '未知错误'));
        setEmbeddingFiles([]);
      }
    };
    loadFiles();
  }, []);

  // 获取 Rerank 模型列表
  useEffect(() => {
    const loadRerankModels = async () => {
      try {
        const res = await configAPI.getRerankModels(null, false); // 只获取启用的
        const providers = res.rerank_models || [];
        
        // 保存完整的供应商和模型结构
        const enabledProviders = providers
          .filter(provider => provider.enable !== false)
          .map(provider => ({
            provider: provider.provider,
            display_name: provider.display_name,
            models: (provider.models || []).filter(model => model.enable !== false),
          }))
          .filter(provider => provider.models.length > 0);
        
        // 按 display_name 排序，与 Rerank模型配置页面保持一致
        enabledProviders.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
        
        setRerankProviders(enabledProviders);
      } catch (error) {
        console.error('加载 Rerank 模型列表失败:', error);
        // 失败时使用默认选项，不显示错误提示
        setRerankProviders([]);
      }
    };
    loadRerankModels();
  }, []);

  // 当供应商改变时，重置模型选择
  useEffect(() => {
    if (rerankProvider) {
      setRerankModel(null);
    }
  }, [rerankProvider]);

  // 当开关关闭时，清空供应商和模型选择
  useEffect(() => {
    if (!rerankEnabled) {
      setRerankProvider(null);
      setRerankModel(null);
    }
  }, [rerankEnabled]);

  const handleSearch = async () => {
    if (!query.trim() || !selectedFile) {
      message.warning('请输入查询语句并选择向量数据');
      return;
    }

    setLoading(true);
    setSearchResult(null);
    try {
      // TODO: 调用检索接口
      // const searchRes = await functionAPI.searchVectors({
      //   query: query.trim(),
      //   file_path: selectedFile,
      //   top_k: topK,
      //   similarity_threshold: similarityThreshold,
      //   rerank_model: rerankModel,
      //   min_chunk_size: minChunkSize,
      // });

      // 模拟检索结果（缺省模式/预览模式）
      await new Promise(resolve => setTimeout(resolve, 1500));
      
      // 获取选中的文件信息
      const fileInfo = embeddingFiles.find((f) => f.file_path === selectedFile);
      
      // 生成模拟的检索结果
      const mockResults = [];
      const resultCount = Math.min(topK, 5);
      
      for (let i = 0; i < resultCount; i++) {
        const similarity = Math.max(
          similarityThreshold,
          0.7 + (Math.random() * 0.3)
        );
        mockResults.push({
          text: `这是检索到的第 ${i + 1} 条相关文档片段。查询语句："${query.trim()}" 与此内容的相似度较高。实际相似度检索功能待实现，当前为预览模式。`,
          similarity: parseFloat(similarity.toFixed(4)),
          chunk_id: i + 1,
          metadata: {
            source: fileInfo?.file_name || 'unknown',
            position: `第 ${i + 1} 个文档块`,
          },
        });
      }
      
      // 计算平均相似度
      const avgSimilarity = mockResults.reduce((sum, r) => sum + r.similarity, 0) / mockResults.length;
      
      const mockSearchResult = {
        query: query.trim(),
        results: mockResults,
        avg_similarity: parseFloat(avgSimilarity.toFixed(4)),
        params: {
          top_k: topK,
          similarity_threshold: similarityThreshold,
          rerank_enabled: rerankEnabled,
          rerank_provider: rerankProvider,
          rerank_model: rerankEnabled ? rerankModel : null,
          min_chunk_size: minChunkSize,
        },
      };

      setSearchResult(mockSearchResult);
      message.success(`检索完成（预览模式），找到 ${mockResults.length} 条结果`);
    } catch (error) {
      message.error(`检索失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const selectedFileInfo = embeddingFiles.find((f) => f.file_path === selectedFile);

  return (
    <div>
      <Title level={2}>
        <SearchOutlined /> 检索测试
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        对已嵌入的文档进行检索测试，支持自定义检索参数和重排序模型
      </Text>

      <Row gutter={[24, 24]}>
        {/* 左侧：配置区域 */}
        <Col xs={24} lg={10}>
          <Card 
            title={
              <Space>
                <SettingOutlined style={{ color: '#1890ff' }} />
                <Text strong>查询与配置</Text>
              </Space>
            }
            style={{ 
              height: '100%',
              boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
            }}
            headStyle={{
              borderBottom: '2px solid #f0f0f0',
              padding: '12px 20px',
            }}
            bodyStyle={{
              padding: '16px 20px',
            }}
          >
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              {/* 输入查询语句 */}
              <div>
                <Space style={{ marginBottom: 8 }}>
                  <FileTextOutlined style={{ color: '#1890ff', fontSize: 14 }} />
                  <Text strong style={{ fontSize: 13 }}>查询语句</Text>
                </Space>
                <TextArea
                  rows={3}
                  placeholder="请输入查询语句..."
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  size="middle"
                  style={{ borderRadius: '6px' }}
                />
              </div>

              {/* 选择向量数据 */}
              <div>
                <Space style={{ marginBottom: 8 }}>
                  <DatabaseOutlined style={{ color: '#52c41a', fontSize: 14 }} />
                  <Text strong style={{ fontSize: 13 }}>向量数据源</Text>
                </Space>
                <Select
                  style={{ width: '100%', borderRadius: '6px' }}
                  placeholder="请选择嵌入文件"
                  value={selectedFile}
                  onChange={setSelectedFile}
                  showSearch
                  size="middle"
                  optionFilterProp="children"
                  filterOption={(input, option) =>
                    (option?.children || '').toString().toLowerCase().includes(input.toLowerCase())
                  }
                >
                  {embeddingFiles.map((file) => (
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
                    <Tag color="green" style={{ margin: 0, borderRadius: '4px' }}>
                      {selectedFileInfo.file_name}
                    </Tag>
                    {selectedFileInfo.file_size && (
                      <Tag color="blue" style={{ margin: 0, borderRadius: '4px' }}>
                        {(selectedFileInfo.file_size / 1024).toFixed(2)} KB
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.provider && (
                      <Tag color="purple" style={{ margin: 0, borderRadius: '4px' }}>
                        {selectedFileInfo.metadata.provider}
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.model_name && (
                      <Tag color="cyan" style={{ margin: 0, borderRadius: '4px' }}>
                        {selectedFileInfo.metadata.model_name}
                      </Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 配置检索参数 - 使用Grid布局 */}
              <Row gutter={[12, 12]}>
                <Col span={12}>
                  <div>
                    <div style={{ 
                      display: 'flex', 
                      justifyContent: 'space-between', 
                      alignItems: 'center',
                      marginBottom: 6,
                    }}>
                      <Text strong style={{ fontSize: 12 }}>Top K</Text>
                      <Tag color="blue" style={{ 
                        borderRadius: '4px',
                        fontSize: '12px',
                        fontWeight: 600,
                        minWidth: '32px',
                        textAlign: 'center',
                        margin: 0,
                      }}>
                        {topK}
                      </Tag>
                    </div>
                    <Slider
                      min={1}
                      max={20}
                      value={topK}
                      onChange={setTopK}
                      tooltip={{ formatter: (value) => `${value}` }}
                      style={{ margin: 0 }}
                    />
                  </div>
                </Col>
                <Col span={12}>
                  <div>
                    <div style={{ 
                      display: 'flex', 
                      justifyContent: 'space-between', 
                      alignItems: 'center',
                      marginBottom: 6,
                    }}>
                      <Text strong style={{ fontSize: 12 }}>相似度阈值</Text>
                      <Tag color="orange" style={{ 
                        borderRadius: '4px',
                        fontSize: '12px',
                        fontWeight: 600,
                        minWidth: '40px',
                        textAlign: 'center',
                        margin: 0,
                      }}>
                        {similarityThreshold.toFixed(1)}
                      </Tag>
                    </div>
                    <Slider
                      min={0.2}
                      max={1}
                      step={0.1}
                      value={similarityThreshold}
                      onChange={setSimilarityThreshold}
                      tooltip={{ formatter: (value) => value?.toFixed(1) }}
                      style={{ margin: 0 }}
                    />
                  </div>
                </Col>
              </Row>

              {/* 重排序和最小文档块 - 横向布局 */}
              <Row gutter={[12, 12]}>
                <Col span={14}>
                  <div>
                    <Space style={{ marginBottom: 8 }}>
                      <RocketOutlined style={{ color: '#722ed1', fontSize: 14 }} />
                      <Text strong style={{ fontSize: 13 }}>重排序</Text>
                    </Space>
                    <div style={{ 
                      display: 'flex', 
                      justifyContent: 'space-between', 
                      alignItems: 'center', 
                      padding: '6px 10px',
                      backgroundColor: rerankEnabled ? '#f6ffed' : '#fafafa',
                      borderRadius: '6px',
                      transition: 'all 0.3s',
                      border: rerankEnabled ? '1px solid #b7eb8f' : '1px solid #e8e8e8',
                      marginBottom: rerankEnabled ? 8 : 0,
                    }}>
                      <Text strong style={{ fontSize: 12 }}>
                        {rerankEnabled && rerankProvider && rerankModel ? (
                          <Space size={4}>
                            <Tag color="success" style={{ margin: 0, fontSize: '10px', padding: '0 4px' }}>已启用</Tag>
                            <Text type="secondary" style={{ fontSize: '11px' }}>
                              {rerankProviders.find(p => p.provider === rerankProvider)?.display_name} / 
                              {rerankProviders.find(p => p.provider === rerankProvider)?.models.find(m => m.name === rerankModel)?.display_name}
                            </Text>
                          </Space>
                        ) : (
                          '启用重排序'
                        )}
                      </Text>
                      <Switch
                        checked={rerankEnabled}
                        onChange={setRerankEnabled}
                        size="small"
                      />
                    </div>
                    {rerankEnabled && (
                      <Space direction="vertical" size="small" style={{ width: '100%', marginTop: 8 }}>
                        <Select
                          style={{ width: '100%', borderRadius: '6px' }}
                          placeholder="选择供应商"
                          value={rerankProvider}
                          onChange={setRerankProvider}
                          size="small"
                        >
                          {rerankProviders.map((provider) => (
                            <Option key={provider.provider} value={provider.provider}>
                              {provider.display_name}
                            </Option>
                          ))}
                        </Select>
                        {rerankProvider && (
                          <Select
                            style={{ width: '100%', borderRadius: '6px' }}
                            placeholder="选择模型"
                            value={rerankModel}
                            onChange={setRerankModel}
                            size="small"
                          >
                            {rerankProviders
                              .find(p => p.provider === rerankProvider)
                              ?.models.map((model) => (
                                <Option key={model.name} value={model.name}>
                                  {model.display_name}
                                </Option>
                              ))}
                          </Select>
                        )}
                      </Space>
                    )}
                  </div>
                </Col>
                <Col span={10}>
                  <div>
                    <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                      最小文档块
                    </Text>
                    <InputNumber
                      style={{ width: '100%', borderRadius: '6px' }}
                      min={0}
                      max={500}
                      value={minChunkSize}
                      onChange={setMinChunkSize}
                      size="middle"
                      addonAfter="字符"
                    />
                  </div>
                </Col>
              </Row>

              {/* 检索按钮 */}
              <div style={{ marginTop: 4 }}>
                <Button
                  type="primary"
                  size="middle"
                  icon={<SearchOutlined />}
                  onClick={handleSearch}
                  loading={loading}
                  disabled={!query.trim() || !selectedFile}
                  block
                  style={{
                    height: '40px',
                    fontSize: '15px',
                    fontWeight: 600,
                    borderRadius: '6px',
                    boxShadow: '0 2px 4px rgba(24,144,255,0.2)',
                  }}
                >
                  {loading ? '检索中...' : '开始检索'}
                </Button>
              </div>
            </Space>
          </Card>
        </Col>

        {/* 右侧：检索结果区域 */}
        <Col xs={24} lg={14}>
          <Card
            title={
              <Space>
                <SearchOutlined />
                <Text strong>检索结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {searchResult ? (
              <Space direction="vertical" size="large" style={{ width: '100%' }}>
                {/* 缺省提示 */}
                <Alert
                  message="预览模式"
                  description="相似度检索功能正在开发中，当前显示的是预览数据。实际检索功能待实现。"
                  type="info"
                  showIcon
                />
                <Tabs
                  items={[
                    {
                      key: 'summary',
                      label: '摘要',
                      children: (
                        <Descriptions bordered column={2}>
                          <Descriptions.Item label="查询语句">
                            <Text strong>{searchResult.query}</Text>
                          </Descriptions.Item>
                          <Descriptions.Item label="检索结果数量">
                            <Tag color="blue">
                              {searchResult.results?.length || 0}
                            </Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="平均相似度">
                            <Tag color="green">
                              {searchResult.avg_similarity
                                ? searchResult.avg_similarity.toFixed(4)
                                : 'N/A'}
                            </Tag>
                          </Descriptions.Item>
                          {searchResult.params && (
                            <>
                              <Descriptions.Item label="Top K">
                                {searchResult.params.top_k}
                              </Descriptions.Item>
                              <Descriptions.Item label="相似度阈值">
                                {searchResult.params.similarity_threshold}
                              </Descriptions.Item>
                              <Descriptions.Item label="重排序">
                                {searchResult.params.rerank_enabled ? (
                                  <Space>
                                    <Tag color="green">已启用</Tag>
                                    {searchResult.params.rerank_provider && (
                                      <Tag>{searchResult.params.rerank_provider}</Tag>
                                    )}
                                    {searchResult.params.rerank_model && (
                                      <Tag>{searchResult.params.rerank_model}</Tag>
                                    )}
                                  </Space>
                                ) : (
                                  <Tag>未启用</Tag>
                                )}
                              </Descriptions.Item>
                              <Descriptions.Item label="最小文档块">
                                {searchResult.params.min_chunk_size}
                              </Descriptions.Item>
                            </>
                          )}
                        </Descriptions>
                      ),
                    },
                    {
                      key: 'results',
                      label: '检索结果',
                      children: (
                        <div>
                          {searchResult.results && searchResult.results.length > 0 ? (
                            <Space
                              direction="vertical"
                              style={{ width: '100%' }}
                              size="large"
                            >
                              {searchResult.results.map((result, index) => (
                                <Card
                                  key={index}
                                  size="small"
                                  title={
                                    <Space>
                                      <Text strong>结果 {index + 1}</Text>
                                      <Tag color="orange">
                                        相似度: {result.similarity?.toFixed(4) || 'N/A'}
                                      </Tag>
                                    </Space>
                                  }
                                >
                                  <div>
                                    <Text strong style={{ display: 'block', marginBottom: 8 }}>
                                      文本内容：
                                    </Text>
                                    <div
                                      style={{
                                        padding: 12,
                                        background: '#f5f5f5',
                                        borderRadius: 4,
                                        marginBottom: 12,
                                        whiteSpace: 'pre-wrap',
                                      }}
                                    >
                                      {result.text || result.content}
                                    </div>
                                    {result.metadata && (
                                      <div>
                                        <Text strong style={{ display: 'block', marginBottom: 8 }}>
                                          元数据：
                                        </Text>
                                        <Descriptions size="small" bordered column={1}>
                                          {Object.entries(result.metadata).map(
                                            ([key, value]) => (
                                              <Descriptions.Item key={key} label={key}>
                                                {typeof value === 'object'
                                                  ? JSON.stringify(value)
                                                  : String(value)}
                                              </Descriptions.Item>
                                            )
                                          )}
                                        </Descriptions>
                                      </div>
                                    )}
                                  </div>
                                </Card>
                              ))}
                            </Space>
                          ) : (
                            <Empty
                              description="未找到匹配的结果"
                              image={Empty.PRESENTED_IMAGE_SIMPLE}
                            />
                          )}
                        </div>
                      ),
                    },
                    {
                      key: 'raw',
                      label: '原始数据',
                      children: (
                        <div style={{ fontSize: 12 }}>
                          <SyntaxHighlighter
                            language="json"
                            style={vscDarkPlus}
                            customStyle={{
                              maxHeight: '600px',
                              overflow: 'auto',
                              borderRadius: '4px',
                            }}
                          >
                            {JSON.stringify(searchResult, null, 2)}
                          </SyntaxHighlighter>
                        </div>
                      ),
                    },
                  ]}
                />
              </Space>
            ) : (
              <Empty
                description="请输入查询语句、选择向量数据并配置参数，然后点击开始检索"
                image={Empty.PRESENTED_IMAGE_SIMPLE}
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default SimilaritySearch;
