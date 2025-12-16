import { DatabaseOutlined } from '@ant-design/icons';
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

const VectorStore = () => {
  const [embeddingFiles, setEmbeddingFiles] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [databases, setDatabases] = useState([]);
  const [selectedDB, setSelectedDB] = useState(null);
  const [indexModes, setIndexModes] = useState([]);
  const [selectedIndexMode, setSelectedIndexMode] = useState(null);
  const [loading, setLoading] = useState(false);
  const [storeResult, setStoreResult] = useState(null);

  // 获取已生成的嵌入文件列表
  useEffect(() => {
    const loadEmbeddingFiles = async () => {
      try {
        // 获取所有嵌入文件，使用较大的page_size来获取所有文件
        const res = await functionAPI.getEmbeddingFiles(1, 1000);
        if (res.success) {
          setEmbeddingFiles(res.files || []);
          if (res.files && res.files.length === 0) {
            message.info('暂无已生成的嵌入文件');
          }
        } else {
          message.error('获取嵌入文件列表失败');
        }
      } catch (error) {
        console.error('加载嵌入文件列表失败:', error);
        message.error('加载嵌入文件列表失败: ' + (error.message || '未知错误'));
        setEmbeddingFiles([]);
      }
    };
    loadEmbeddingFiles();
  }, []);

  // 获取向量数据库配置
  useEffect(() => {
    configAPI.getVectorDatabases().then((res) => {
      setDatabases(res.vector_databases || []);
    });
  }, []);

  // 当选择数据库时，更新索引模式
  useEffect(() => {
    if (selectedDB) {
      const db = databases.find((d) => d.name === selectedDB);
      if (db) {
        // 只显示已启用的索引模式
        const enabledModes = (db.index_modes || []).filter(mode => mode.enable !== false);
        setIndexModes(enabledModes);
      }
      setSelectedIndexMode(null);
    }
  }, [selectedDB, databases]);

  const handleStore = async () => {
    if (!selectedFile || !selectedDB || !selectedIndexMode) {
      message.warning('请完成所有必填项：嵌入文件、向量数据库、索引模式');
      return;
    }

    setLoading(true);
    setStoreResult(null);
    
    try {
      // TODO: 调用向量入库接口
      // const storeRes = await functionAPI.storeVectors({
      //   file_path: selectedFile,
      //   db_name: selectedDB,
      //   index_mode: selectedIndexMode,
      // });

      // 模拟入库结果（缺省模式/预览模式）
      await new Promise(resolve => setTimeout(resolve, 1500));
      
      const currentTime = new Date().toISOString();
      const selectedDBObj = databases.find((d) => d.name === selectedDB);
      const selectedIndexModeObj = indexModes.find((m) => m.name === selectedIndexMode);
      const selectedFileInfo = embeddingFiles.find(f => f.file_path === selectedFile);
      
      // 生成模拟的入库结果
      const mockResult = {
        db_name: selectedDB,
        db_display_name: selectedDBObj?.display_name || selectedDB,
        index_mode: selectedIndexMode,
        index_display_name: selectedIndexModeObj?.display_name || selectedIndexMode,
        collection_name: `${selectedFileInfo?.file_name?.replace('.json', '') || 'collection'}_${selectedDB}_${Date.now()}`,
        vector_count: selectedFileInfo?.metadata?.total_chunks || 10,
        status: 'success',
        timestamp: currentTime,
        file_path: selectedFile,
        metadata: {
          filename: selectedFileInfo?.file_name || 'unknown',
          dimensions: selectedFileInfo?.metadata?.dimensions || 1536,
          provider: selectedFileInfo?.metadata?.provider || 'unknown',
          model_name: selectedFileInfo?.metadata?.model_name || 'unknown',
        },
      };

      setStoreResult(mockResult);
      message.success('向量数据入库完成（预览模式）');
    } catch (error) {
      message.error(`入库失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const selectedDBObj = databases.find((d) => d.name === selectedDB);
  const selectedIndexModeObj = indexModes.find((m) => m.name === selectedIndexMode);
  const selectedFileInfo = embeddingFiles.find(f => f.file_path === selectedFile);

  return (
    <div>
      <Title level={2}>
        <DatabaseOutlined /> 向量存储
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        将嵌入向量数据存储到向量数据库中，会创建集合并建立索引～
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
              {/* 选择嵌入文件 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  选择嵌入文件
                </Text>
                <Select
                  style={{ width: '100%' }}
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
                    <Tag color="green" style={{ margin: 0 }}>{selectedFileInfo.file_name}</Tag>
                    {selectedFileInfo.file_size && (
                      <Tag color="blue" style={{ margin: 0 }}>
                        {(selectedFileInfo.file_size / 1024).toFixed(2)} KB
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.provider && (
                      <Tag color="purple" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.provider}
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.model_name && (
                      <Tag color="cyan" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.model_name}
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.dimensions && (
                      <Tag color="green" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.dimensions}维
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.total_chunks && (
                      <Tag color="orange" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.total_chunks} 向量
                      </Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 选择向量数据库和索引模式 - 横向布局 */}
              <Row gutter={[12, 12]}>
                <Col span={12}>
                  <div>
                    <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                      向量数据库
                    </Text>
                    <Select
                      style={{ width: '100%' }}
                      placeholder="选择数据库"
                      value={selectedDB}
                      onChange={setSelectedDB}
                      disabled={!selectedFile}
                      size="middle"
                    >
                      {databases.map((db) => (
                        <Option key={db.name} value={db.name}>
                          {db.display_name}
                        </Option>
                      ))}
                    </Select>
                  </div>
                </Col>
                <Col span={12}>
                  {selectedDB && indexModes.length > 0 && (
                    <div>
                      <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                        索引模式
                      </Text>
                      <Select
                        style={{ width: '100%' }}
                        placeholder="选择索引模式"
                        value={selectedIndexMode}
                        onChange={setSelectedIndexMode}
                        size="middle"
                      >
                        {indexModes.map((mode) => (
                          <Option key={mode.name} value={mode.name}>
                            {mode.display_name}
                          </Option>
                        ))}
                      </Select>
                    </div>
                  )}
                </Col>
              </Row>

              {/* 数据库和索引信息 */}
              {(selectedDBObj || selectedIndexModeObj) && (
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
                  {selectedDBObj && (
                    <Tag color="blue" style={{ margin: 0, fontSize: '11px' }}>
                      {selectedDBObj.display_name}
                    </Tag>
                  )}
                  {selectedIndexModeObj && (
                    <Tag color="green" style={{ margin: 0, fontSize: '11px' }}>
                      {selectedIndexModeObj.display_name}
                    </Tag>
                  )}
                </div>
              )}

              {/* 向量化并入库按钮 */}
              <div>
                <Button
                  type="primary"
                  size="middle"
                  onClick={handleStore}
                  loading={loading}
                  disabled={!selectedFile || !selectedDB || !selectedIndexMode}
                  block
                  style={{
                    height: '40px',
                    fontSize: '15px',
                    fontWeight: 600,
                    borderRadius: '6px',
                  }}
                >
                  {loading ? '入库中...' : '向量化并入库'}
                </Button>
              </div>
            </Space>
          </Card>
        </Col>

        {/* 右侧：入库结果区域 */}
        <Col xs={24} lg={14}>
          <Card 
            title={
              <Space>
                <DatabaseOutlined />
                <Text strong>入库结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {storeResult ? (
              <Space direction="vertical" size="large" style={{ width: '100%' }}>
                {/* 缺省提示 */}
                <Alert
                  message="预览模式"
                  description="向量数据入库功能正在开发中，当前显示的是预览数据。实际入库功能待实现。"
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
                          <Descriptions.Item label="数据库">
                            <Tag color="blue">{storeResult.db_display_name || storeResult.db_name}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="索引模式">
                            <Tag color="purple">{storeResult.index_display_name || storeResult.index_mode}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="集合名称">
                            <Text code style={{ fontSize: 12 }}>{storeResult.collection_name}</Text>
                          </Descriptions.Item>
                          <Descriptions.Item label="向量数量">
                            <Tag color="green">{storeResult.vector_count}</Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="状态">
                            <Tag color={storeResult.status === 'success' ? 'green' : 'red'}>
                              {storeResult.status}
                            </Tag>
                          </Descriptions.Item>
                          <Descriptions.Item label="时间戳">
                            {storeResult.timestamp ? new Date(storeResult.timestamp).toLocaleString('zh-CN') : '-'}
                          </Descriptions.Item>
                          {storeResult.metadata && (
                            <>
                              <Descriptions.Item label="文件名">
                                {storeResult.metadata.filename}
                              </Descriptions.Item>
                              <Descriptions.Item label="向量维度">
                                <Tag color="orange">{storeResult.metadata.dimensions}</Tag>
                              </Descriptions.Item>
                              <Descriptions.Item label="嵌入提供商">
                                <Tag color="cyan">{storeResult.metadata.provider}</Tag>
                              </Descriptions.Item>
                              <Descriptions.Item label="嵌入模型">
                                <Tag color="cyan">{storeResult.metadata.model_name}</Tag>
                              </Descriptions.Item>
                            </>
                          )}
                        </Descriptions>
                      ),
                    },
                    {
                      key: 'preview',
                      label: '入库预览',
                      children: (
                        <div>
                          <div style={{ marginBottom: 16 }}>
                            <Text strong>入库信息预览</Text>
                          </div>
                          <SyntaxHighlighter
                            language="json"
                            style={vscDarkPlus}
                            customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                          >
                            {JSON.stringify(
                              {
                                collection_name: storeResult.collection_name,
                                db_name: storeResult.db_display_name || storeResult.db_name,
                                index_mode: storeResult.index_display_name || storeResult.index_mode,
                                vector_count: storeResult.vector_count,
                                status: storeResult.status,
                                timestamp: storeResult.timestamp,
                              },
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
                            注意：完整入库数据较大，此处仅显示元数据
                          </div>
                          <SyntaxHighlighter
                            language="json"
                            style={vscDarkPlus}
                            customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                          >
                            {JSON.stringify(storeResult, null, 2)}
                          </SyntaxHighlighter>
                        </div>
                      ),
                    },
                  ]}
                />
              </Space>
            ) : (
              <Empty 
                description="请选择嵌入文件、向量数据库和索引模式，然后点击向量化并入库"
                image={Empty.PRESENTED_IMAGE_SIMPLE}
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default VectorStore;
