import { FileTextOutlined, FolderOpenOutlined, UploadOutlined } from '@ant-design/icons';
import {
    Alert,
    Button,
    Card,
    Col,
    Empty,
    message,
    Pagination,
    Row,
    Select,
    Space,
    Tag,
    Typography,
    Upload
} from 'antd';
import React, { useCallback, useEffect, useState } from 'react';
import { loadAPI, manageAPI } from '../../api';

const { Title, Text } = Typography;
const { Option } = Select;

const DocumentLoad = () => {
  const [file, setFile] = useState(null);
  const [fileInfo, setFileInfo] = useState(null);
  const [detectedType, setDetectedType] = useState(null);
  const [loadingState, setLoadingState] = useState(false);
  const [loadResult, setLoadResult] = useState(null);
  
  // 加载配置相关状态
  const [fileTypeMap, setFileTypeMap] = useState(null); // 扩展名到文件类型的映射
  const [loaderTypes, setLoaderTypes] = useState([]);
  const [selectedLoaderType, setSelectedLoaderType] = useState(null);
  const [availableSplitters, setAvailableSplitters] = useState([]);
  const [selectedSplitter, setSelectedSplitter] = useState(null);
  
  // 分页相关状态
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

  // 根据扩展名获取文件类型（从文件类型映射中查找）
  const getFileTypeFromExtension = useCallback((extension, fileTypeMap) => {
    if (!extension || !fileTypeMap) return null;

    // 处理扩展名：移除点号，转换为小写
    const ext = extension.toLowerCase().replace(/^\./, '');
    
    // 从映射中查找
    for (const [fileType, extensions] of Object.entries(fileTypeMap)) {
      const normalizedExts = extensions.map(e => e.toLowerCase().replace(/^\./, ''));
      if (normalizedExts.includes(ext)) {
        return fileType;
      }
    }
    
    return null;
  }, []);

  // 当文件上传后，根据文件扩展名获取加载器列表
  useEffect(() => {
    if (!fileInfo) {
      setDetectedType(null);
      setLoaderTypes([]);
      setSelectedLoaderType(null);
      setAvailableSplitters([]);
      setSelectedSplitter(null);
      return;
    }

    // 从扩展名推断文件类型，然后调用新接口获取加载器列表
    const loadLoadersByFileType = async () => {
      try {
        // 首先需要获取文件类型映射（扩展名到文件类型的映射）
        let fileTypeMapData = fileTypeMap;
        if (!fileTypeMapData) {
          // 如果没有映射，先获取所有加载器来构建映射
          try {
            const allLoadersRes = await loadAPI.getFileTypeLoaders(null, true); // 获取所有加载器
            if (allLoadersRes?.success && allLoadersRes?.data?.loaders) {
              // 构建扩展名到文件类型的映射
              const map = {};
              const fileTypeNames = {};
              
              // 从 manageAPI 获取文件类型信息（包含扩展名）
              const configRes = await manageAPI.getLoadersByFileType(true);
              if (configRes?.success && configRes?.data?.document_loaders) {
                for (const fileTypeCfg of configRes.data.document_loaders) {
                  map[fileTypeCfg.file_type] = fileTypeCfg.extensions || [];
                  fileTypeNames[fileTypeCfg.file_type] = fileTypeCfg.display_name || fileTypeCfg.file_type;
                }
                setFileTypeMap(map);
                fileTypeMapData = map;
              }
            }
          } catch (error) {
            console.error('获取文件类型映射失败:', error);
            message.error('获取文件类型信息失败');
            return;
          }
        }

        // 从扩展名推断文件类型
        const fileType = getFileTypeFromExtension(fileInfo.extension, fileTypeMapData);

        // 如果找到了文件类型，调用新接口获取加载器列表
        if (fileType) {
          const res = await loadAPI.getFileTypeLoaders(fileType, false); // 不包含禁用的
          
          if (res?.success && res?.data?.loaders) {
            const loaders = res.data.loaders;
            
            // 转换为页面需要的格式
            const formattedLoaders = loaders.map(loader => ({
              id: loader.loader_id,
              name: loader.loader_id,
              display_name: loader.loader_name || loader.loader_id,
              description: loader.description || '',
              class_path: loader.class_path || '',
              enable: loader.enable !== false,
              file_type: loader.file_type,
              params: loader.params || {},
              param_comments: {}, // 新接口暂时没有注释
            }));

            // 获取文件类型显示名称
            const configRes = await manageAPI.getLoadersByFileType(true);
            let fileTypeDisplayName = fileType;
            if (configRes?.success && configRes?.data?.document_loaders) {
              const fileTypeCfg = configRes.data.document_loaders.find(
                ft => ft.file_type === fileType
              );
              if (fileTypeCfg) {
                fileTypeDisplayName = fileTypeCfg.display_name || fileType;
              }
            }

            setDetectedType({
              name: fileType,
              display_name: fileTypeDisplayName,
              description: '',
              enabled: true,
            });
            setLoaderTypes(formattedLoaders);
            
            // 自动选择第一个启用的加载器
            const enabledLoaders = formattedLoaders.filter(l => l.enable);
            if (enabledLoaders.length === 1) {
              setSelectedLoaderType(enabledLoaders[0].id || enabledLoaders[0].name);
            } else if (enabledLoaders.length > 1) {
              setSelectedLoaderType(null);
            } else {
              setSelectedLoaderType(null);
              if (formattedLoaders.length > 0) {
                message.warning('该文件类型没有启用的加载器，请在配置页面启用加载器');
              }
            }
          } else {
            setDetectedType(null);
            setLoaderTypes([]);
            setSelectedLoaderType(null);
            message.warning('未找到该文件类型的加载器');
          }
        } else {
          setDetectedType(null);
          setLoaderTypes([]);
          setSelectedLoaderType(null);
          setAvailableSplitters([]);
          setSelectedSplitter(null);
          message.warning('无法识别文件类型，请检查文件扩展名');
        }
      } catch (error) {
        console.error('获取加载器列表失败:', error);
        message.error(`获取加载器列表失败: ${error.message || error}`);
        setDetectedType(null);
        setLoaderTypes([]);
        setSelectedLoaderType(null);
      }
    };

    loadLoadersByFileType();
  }, [fileInfo, fileTypeMap, getFileTypeFromExtension]);

  // 当选择的加载器变化时，更新可用的切分策略
  useEffect(() => {
    if (!selectedLoaderType || !detectedType) {
      setAvailableSplitters([]);
      setSelectedSplitter(null);
      return;
    }

    const selectedLoader = loaderTypes.find(l => (l.id || l.name) === selectedLoaderType);
    if (!selectedLoader) {
      setAvailableSplitters([]);
      setSelectedSplitter(null);
      return;
    }

    // 从选中的加载器中获取 splitters 信息
    // 注意：splitters 信息需要从 manageAPI 获取完整配置
    const loadSplitters = async () => {
      try {
        // 获取该文件类型的完整配置（包含 splitters 详细信息）
        const configRes = await manageAPI.getLoadersByFileType(true);
        if (configRes?.success && configRes?.data?.document_loaders) {
          const fileTypeCfg = configRes.data.document_loaders.find(
            ft => ft.file_type === detectedType.name
          );
          const loaderConfig = fileTypeCfg?.loaders?.find(l => l.id === selectedLoaderType);
          
          if (loaderConfig && loaderConfig.splitters && Array.isArray(loaderConfig.splitters)) {
            // 获取切分器模板信息
            const textSplitters = configRes.data.text_splitters || configRes.data.splitters || [];
            const splitterTemplateMap = {};
            textSplitters.forEach(s => {
              splitterTemplateMap[s.id] = s;
            });

            const availableSplittersList = loaderConfig.splitters
              .map(splitterConfig => {
                const splitterId = splitterConfig.id || splitterConfig;
                const template = splitterTemplateMap[splitterId];
                return {
                  id: splitterId,
                  name: template?.display_name || splitterId,
                  desc: template?.description || '',
                  params: {
                    ...(template?.template_params || {}),
                    ...(splitterConfig.params || {}),
                  },
                };
              })
              .filter(s => s.id); // 过滤掉无效的切分器

            setAvailableSplitters(availableSplittersList);
            
            // 默认选择第一个切分策略
            if (availableSplittersList.length > 0) {
              setSelectedSplitter(availableSplittersList[0].id);
            } else {
              setSelectedSplitter(null);
              message.warning('该加载器没有配置切分策略');
            }
          } else {
            setAvailableSplitters([]);
            setSelectedSplitter(null);
            message.warning('该加载器没有配置切分策略');
          }
        } else {
          setAvailableSplitters([]);
          setSelectedSplitter(null);
        }
      } catch (error) {
        console.error('获取切分策略失败:', error);
        setAvailableSplitters([]);
        setSelectedSplitter(null);
        message.error('获取切分策略失败');
      }
    };

    loadSplitters();
  }, [selectedLoaderType, loaderTypes, detectedType]);


  const handleFileChange = (info) => {
    const fileObj = info.file.originFileObj || info.file;
    
    if (!fileObj) {
      setFile(null);
      setFileInfo(null);
      setDetectedType(null);
      setSelectedLoaderType(null);
      setAvailableSplitters([]);
      setSelectedSplitter(null);
      setLoadResult(null);
      return;
    }

    const fileName = fileObj.name;
    const lastDotIndex = fileName.lastIndexOf('.');
    const extension = lastDotIndex >= 0 ? fileName.substring(lastDotIndex) : '';

    setFile(fileObj);
    setFileInfo({
      name: fileName,
      size: fileObj.size,
      type: fileObj.type,
      extension: extension,
    });
    setLoadResult(null);

    // 文件类型检测会在 useEffect 中自动完成
    // 这里只做基本的验证提示
    if (!extension) {
      message.warning('无法识别文件类型: 无扩展名');
    }
  };

  const handleLoad = async () => {
    if (!file || !detectedType || !selectedLoaderType || !selectedSplitter) {
      message.warning('请完成所有必填项：文件、加载器类型、切分策略');
      return;
    }

    if (!detectedType.enabled) {
      message.error('该文档类型已被禁用，无法加载');
      return;
    }

    // 检查选中的加载器是否启用
    const selectedLoader = loaderTypes.find(l => (l.id || l.name) === selectedLoaderType);
    if (selectedLoader && !selectedLoader.enable) {
      message.error('选中的加载器已被禁用，请选择其他加载器');
      return;
    }

    setLoadingState(true);
    setLoadResult(null);
    
    try {
      // 获取切分策略参数
      const selectedSplitterInfo = availableSplitters.find(s => s.id === selectedSplitter);
      const splitterParams = selectedSplitterInfo?.params || {};
      
      // 调用加载接口
      const loadRes = await loadAPI.loadDocument(
        file,
        selectedLoaderType,
        selectedSplitter,
        splitterParams
      );
      
      if (!loadRes.success) {
        throw new Error(loadRes.message || '加载失败');
      }

      // 格式化结果用于展示
      const resultData = {
        metadata: loadRes.data.metadata,
        chunks: loadRes.data.chunks,
        filename: loadRes.data.filename,
        file_path: loadRes.data.file_path,
      };

      setLoadResult(resultData);
      setCurrentPage(1); // 重置到第一页
      message.success(`文档加载完成，共生成 ${loadRes.data.chunks.length} 个文档块`);
    } catch (error) {
      console.error('加载失败:', error);
      const errorMessage = error.response?.data?.detail || error.message || '加载失败，请检查控制台日志';
      message.error(`加载失败: ${errorMessage}`);
    } finally {
      setLoadingState(false);
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  };

  const selectedLoaderInfo = loaderTypes.find(l => (l.id || l.name) === selectedLoaderType);

  return (
    <div>
      <Title level={2}>
        <FolderOpenOutlined /> 文档加载
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        加载并提取文件中的内容，会进行简单分块，会保存文档～
      </Text>

      <Row gutter={[24, 24]}>
        {/* 左侧：配置区域 */}
        <Col xs={24} lg={8}>
          <Card 
            title="文件与配置" 
            style={{ height: '100%' }}
            headStyle={{ padding: '12px 20px' }}
            bodyStyle={{ padding: '16px 20px' }}
          >
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              {/* 文件上传 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  上传文件
                </Text>
                <Upload
                  beforeUpload={() => false}
                  onChange={handleFileChange}
                  maxCount={1}
                  showUploadList={false}
                >
                  <Button icon={<UploadOutlined />} block size="middle">
                    选择文件
                  </Button>
                </Upload>
                {fileInfo && (
                  <div style={{ 
                    marginTop: 8,
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '6px',
                    alignItems: 'center',
                  }}>
                    <Tag color="green" style={{ margin: 0 }}>{fileInfo.name}</Tag>
                    <Tag color="blue" style={{ margin: 0 }}>{formatFileSize(fileInfo.size)}</Tag>
                    {fileInfo.extension && (
                      <Tag color="cyan" style={{ margin: 0 }}>{fileInfo.extension}</Tag>
                    )}
                    {detectedType && (
                      <Tag color={detectedType.enabled ? 'green' : 'red'} style={{ margin: 0 }}>
                        {detectedType.display_name}
                      </Tag>
                    )}
                    {detectedType && !detectedType.enabled && (
                      <Tag color="red" style={{ margin: 0 }}>已禁用</Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 加载器类型选择和开始加载按钮 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  加载器类型
                </Text>
                <Row gutter={8} align="middle">
                  <Col flex="auto">
                    {!fileInfo || !detectedType || !detectedType.enabled ? (
                      <Select
                        style={{ width: '100%' }}
                        placeholder="请先上传文件"
                        disabled
                        size="middle"
                      />
                    ) : loaderTypes.length > 0 ? (
                      <Select
                        style={{ width: '100%' }}
                        placeholder="请选择加载器类型"
                        value={selectedLoaderType}
                        onChange={setSelectedLoaderType}
                        disabled={!fileInfo || !detectedType || !detectedType.enabled}
                        size="middle"
                      >
                        {loaderTypes.map((loader) => (
                          <Option 
                            key={`${loader.id || loader.name}-${loader.file_type}`} 
                            value={loader.id || loader.name}
                            disabled={!loader.enable}
                          >
                            <Space>
                              <Text strong={loader.enable} type={loader.enable ? undefined : 'secondary'}>
                                {loader.display_name}
                              </Text>
                              {!loader.enable && (
                                <Tag color="default" style={{ margin: 0, fontSize: '10px' }}>已禁用</Tag>
                              )}
                              {loader.library && (
                                <Tag color="purple" style={{ margin: 0, fontSize: '11px' }}>{loader.library}</Tag>
                              )}
                            </Space>
                          </Option>
                        ))}
                      </Select>
                    ) : (
                      <Alert
                        message="无可用的加载器类型"
                        type="warning"
                        size="small"
                        showIcon
                        style={{ margin: 0 }}
                      />
                    )}
                  </Col>
                  <Col flex="none">
                    <Button
                      type="primary"
                      size="middle"
                      onClick={handleLoad}
                      loading={loadingState}
                      disabled={
                        !file || 
                        !detectedType || 
                        !detectedType.enabled || 
                        !selectedLoaderType || 
                        !selectedSplitter ||
                        (selectedLoaderInfo && !selectedLoaderInfo.enable)
                      }
                    >
                      {loadingState ? '加载中...' : '开始加载'}
                    </Button>
                  </Col>
                </Row>
                {selectedLoaderInfo && (
                  <div style={{ 
                    marginTop: 8,
                    padding: '8px 12px',
                    backgroundColor: selectedLoaderInfo.enable ? '#fafafa' : '#fff7e6',
                    borderRadius: '6px',
                    border: `1px solid ${selectedLoaderInfo.enable ? '#e8e8e8' : '#ffd591'}`,
                  }}>
                    <Space direction="vertical" size="small" style={{ width: '100%' }}>
                      {!selectedLoaderInfo.enable && (
                        <div>
                          <Tag color="orange" style={{ margin: 0, fontSize: '11px' }}>
                            该加载器已被禁用，无法使用
                          </Tag>
                        </div>
                      )}
                      <div>
                        <Text type="secondary" style={{ fontSize: 11 }}>库: </Text>
                        <Tag color="purple" style={{ margin: 0, fontSize: '11px' }}>
                          {(() => {
                            // 从 class_path 中提取库名（第一个点号前的部分）
                            const classPath = selectedLoaderInfo.class_path || '';
                            if (classPath) {
                              const parts = classPath.split('.');
                              return parts.length > 0 ? parts[0] : classPath;
                            }
                            return '-';
                          })()}
                        </Tag>
                      </div>
                      {selectedLoaderInfo.description && (
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          {selectedLoaderInfo.description}
                        </Text>
                      )}
                      {selectedLoaderInfo.output_format && (
                        <div>
                          <Text type="secondary" style={{ fontSize: 11 }}>输出格式: </Text>
                          <Tag color="cyan" style={{ margin: 0, fontSize: '11px' }}>
                            {selectedLoaderInfo.output_format}
                          </Tag>
                        </div>
                      )}
                      {selectedLoaderInfo.params && Object.keys(selectedLoaderInfo.params).length > 0 && (
                        <div>
                          <Text type="secondary" style={{ fontSize: 11 }}>参数: </Text>
                          <div style={{ 
                            marginTop: 4,
                            padding: '8px 10px',
                            backgroundColor: '#f0f7ff',
                            borderRadius: '4px',
                            border: '1px solid #d4e8ff',
                            maxHeight: '200px',
                            overflowY: 'auto'
                          }}>
                            {(() => {
                              // 获取参数注释
                              const paramComments = selectedLoaderInfo.param_comments || {};
                              
                              // 递归渲染嵌套对象参数
                              const renderParams = (params, parentKey = '', level = 0) => {
                                if (!params || typeof params !== 'object') {
                                  return null;
                                }
                                
                                return Object.entries(params).map(([key, value]) => {
                                  const isObject = typeof value === 'object' && value !== null && !Array.isArray(value);
                                  const isArray = Array.isArray(value);
                                  const fullKey = parentKey ? `${parentKey}.${key}` : key;
                                  // 获取当前参数的注释
                                  const comment = paramComments[fullKey] || paramComments[key];
                                  
                                  return (
                                    <div 
                                      key={fullKey} 
                                      style={{ 
                                        marginBottom: level === 0 ? 6 : 3,
                                        marginLeft: level * 12,
                                        fontSize: '12px'
                                      }}
                                    >
                                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 4 }}>
                                        <div style={{ minWidth: level === 0 ? 'auto' : '80px' }}>
                                          <Text 
                                            type="secondary" 
                                            style={{ 
                                              fontSize: '12px',
                                              fontWeight: level === 0 ? 500 : 400,
                                              color: level === 0 ? '#595959' : '#8c8c8c',
                                              display: 'block'
                                            }}
                                          >
                                            {level > 0 ? '└─ ' : ''}{key}:
                                          </Text>
                                          {comment && (
                                            <Text 
                                              type="secondary" 
                                              style={{ 
                                                fontSize: '11px',
                                                color: '#8c8c8c',
                                                display: 'block',
                                                marginTop: 2,
                                                fontStyle: 'italic'
                                              }}
                                            >
                                              {comment}
                                            </Text>
                                          )}
                                        </div>
                                        <div style={{ flex: 1 }}>
                                          {isObject ? (
                                            <div style={{ 
                                              marginLeft: 4,
                                              paddingLeft: 8,
                                              borderLeft: '2px solid #d4e8ff'
                                            }}>
                                              {renderParams(value, fullKey, level + 1)}
                                            </div>
                                          ) : isArray ? (
                                            <Tag color="orange" style={{ margin: 0, fontSize: '12px' }}>
                                              {JSON.stringify(value)}
                                            </Tag>
                                          ) : (
                                            <Tag color="blue" style={{ margin: 0, fontSize: '12px' }}>
                                              {String(value)}
                                            </Tag>
                                          )}
                                        </div>
                                      </div>
                                    </div>
                                  );
                                });
                              };
                              
                              return renderParams(selectedLoaderInfo.params);
                            })()}
                          </div>
                        </div>
                      )}
                    </Space>
                  </div>
                )}
              </div>

              {/* 切分策略选择 */}
              {selectedLoaderType && availableSplitters.length > 0 && (
                <div>
                  <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                    切分策略
                  </Text>
                  <Select
                    style={{ width: '100%' }}
                    placeholder="请选择切分策略"
                    value={selectedSplitter}
                    onChange={setSelectedSplitter}
                    size="middle"
                  >
                    {availableSplitters.map((splitter) => (
                      <Option key={splitter.id} value={splitter.id}>
                        <Space>
                          <Text strong>{splitter.name}</Text>
                          {splitter.label && (
                            <Tag color="gold" style={{ margin: 0, fontSize: '10px' }}>{splitter.label}</Tag>
                          )}
                          {splitter.priority === 1 && !splitter.label && (
                            <Tag color="blue" style={{ margin: 0, fontSize: '10px' }}>推荐</Tag>
                          )}
                          {splitter.priority && splitter.priority !== 1 && (
                            <Tag style={{ margin: 0, fontSize: '10px' }}>优先级: {splitter.priority}</Tag>
                          )}
                        </Space>
                      </Option>
                    ))}
                  </Select>
                  {selectedSplitter && (() => {
                    const selectedSplitterInfo = availableSplitters.find(s => s.id === selectedSplitter);
                    // 切分策略参数显示（不再依赖 loadingConfig）
                    return selectedSplitterInfo ? (
                      <div style={{ 
                        marginTop: 8,
                        padding: '8px 12px',
                        backgroundColor: '#f0f7ff',
                        borderRadius: '6px',
                        border: '1px solid #d4e8ff',
                      }}>
                        <Space direction="vertical" size="small" style={{ width: '100%' }}>
                          {selectedSplitterInfo.reason && (
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {selectedSplitterInfo.reason}
                            </Text>
                          )}
                          {selectedSplitterInfo.desc && (
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {selectedSplitterInfo.desc}
                            </Text>
                          )}
                          {selectedSplitterInfo.params && Object.keys(selectedSplitterInfo.params).length > 0 && (
                            <div>
                              <Text type="secondary" style={{ fontSize: 11 }}>参数: </Text>
                              <div style={{ 
                                marginTop: 4,
                                padding: '8px 10px',
                                backgroundColor: '#fff7e6',
                                borderRadius: '4px',
                                border: '1px solid #ffe7ba',
                              }}>
                                {(() => {
                                  // 参数注释（新接口暂时没有注释信息）
                                  const templateComments = {};
                                  
                                  // 递归渲染嵌套对象参数
                                  const renderParams = (params, parentKey = '', level = 0) => {
                                    if (!params || typeof params !== 'object') {
                                      return null;
                                    }
                                    
                                    return Object.entries(params).map(([key, value]) => {
                                      const isObject = typeof value === 'object' && value !== null && !Array.isArray(value);
                                      const isArray = Array.isArray(value);
                                      const fullKey = parentKey ? `${parentKey}.${key}` : key;
                                      // 获取当前参数的注释
                                      const comment = templateComments[fullKey] || templateComments[key];
                                      
                                      return (
                                        <div 
                                          key={fullKey} 
                                          style={{ 
                                            marginBottom: level === 0 ? 6 : 3,
                                            marginLeft: level * 12,
                                            fontSize: '12px'
                                          }}
                                        >
                                          <div style={{ display: 'flex', alignItems: 'flex-start', gap: 4 }}>
                                            <div style={{ minWidth: level === 0 ? 'auto' : '80px' }}>
                                              <Text 
                                                type="secondary" 
                                                style={{ 
                                                  fontSize: '12px',
                                                  fontWeight: level === 0 ? 500 : 400,
                                                  color: level === 0 ? '#595959' : '#8c8c8c',
                                                  display: 'block'
                                                }}
                                              >
                                                {level > 0 ? '└─ ' : ''}{key}:
                                              </Text>
                                              {comment && (
                                                <Text 
                                                  type="secondary" 
                                                  style={{ 
                                                    fontSize: '11px',
                                                    color: '#8c8c8c',
                                                    display: 'block',
                                                    marginTop: 2,
                                                    fontStyle: 'italic'
                                                  }}
                                                >
                                                  {comment}
                                                </Text>
                                              )}
                                            </div>
                                            <div style={{ flex: 1 }}>
                                              {isObject ? (
                                                <div style={{ 
                                                  marginLeft: 4,
                                                  paddingLeft: 8,
                                                  borderLeft: '2px solid #ffe7ba'
                                                }}>
                                                  {renderParams(value, fullKey, level + 1)}
                                                </div>
                                              ) : isArray ? (
                                                <Tag color="orange" style={{ margin: 0, fontSize: '12px' }}>
                                                  {JSON.stringify(value)}
                                                </Tag>
                                              ) : (
                                                <Tag color="orange" style={{ margin: 0, fontSize: '12px' }}>
                                                  {String(value)}
                                                </Tag>
                                              )}
                                            </div>
                                          </div>
                                        </div>
                                      );
                                    });
                                  };
                                  
                                  return renderParams(selectedSplitterInfo.params);
                                })()}
                              </div>
                            </div>
                          )}
                        </Space>
                      </div>
                    ) : null;
                  })()}
                </div>
              )}
            </Space>
          </Card>
        </Col>

        {/* 右侧：加载结果区域 */}
        <Col xs={24} lg={16}>
          <Card 
            title={
              <Space>
                <FolderOpenOutlined />
                <Text strong>加载结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {loadResult ? (
              <Space direction="vertical" size="large" style={{ width: '100%' }}>
                {/* 文档块预览 - 分页卡片布局 */}
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                    <Text strong style={{ fontSize: 16 }}>
                      切片预览
                      <Tag color="blue" style={{ marginLeft: 8 }}>
                        {loadResult.chunks?.length || 0} 切片
                      </Tag>
                    </Text>
                  </div>
                  {loadResult.chunks && loadResult.chunks.length > 0 ? (
                    <>
                      {/* 卡片网格布局 */}
                      <Row gutter={[16, 16]}>
                        {loadResult.chunks
                          .slice((currentPage - 1) * pageSize, currentPage * pageSize)
                          .map((chunk, index) => {
                            const globalIndex = (currentPage - 1) * pageSize + index;
                            const fileId = chunk.metadata?.file_id || loadResult.metadata?.file_id || '';
                            const chunkIndex = chunk.metadata?.chunk_index ?? globalIndex;
                            // chunk_id格式：文件ID（UUID无横线）_切片序号（0, 1, 2, 3...）
                            const chunkId = chunk.metadata?.chunk_id || `${fileId}_${chunkIndex}`;
                            // 只显示文件名，不显示路径
                            const sourceFileFull = chunk.metadata?.source || loadResult.metadata?.file_name || '';
                            const sourceFile = sourceFileFull.split('/').pop() || sourceFileFull.split('\\').pop() || sourceFileFull;
                            const contentLength = chunk.content?.length || 0;
                            
                            return (
                              <Col xs={24} sm={12} key={globalIndex}>
                                <Card
                                  size="small"
                                  style={{
                                    height: '100%',
                                    backgroundColor: '#fff',
                                    border: '1px solid #e8e8e8',
                                    borderRadius: '8px',
                                    boxShadow: '0 2px 4px rgba(0,0,0,0.05)',
                                  }}
                                  bodyStyle={{ padding: '16px' }}
                                >
                                  {/* 切片编号和ID */}
                                  <div style={{ marginBottom: 12 }}>
                                    <Space>
                                      <Text strong style={{ fontSize: 16, color: '#1890ff' }}>
                                        #{globalIndex + 1}
                                      </Text>
                                      <Text type="secondary" style={{ fontSize: 12, fontFamily: 'monospace' }}>
                                        ID {chunkId}
                                      </Text>
                                    </Space>
                                  </div>
                                  
                                  {/* 切片内容预览 */}
                                  <div
                                    style={{
                                      minHeight: '120px',
                                      maxHeight: '200px',
                                      overflow: 'auto',
                                      whiteSpace: 'pre-wrap',
                                      wordBreak: 'break-word',
                                      fontSize: '13px',
                                      lineHeight: '1.6',
                                      padding: '12px',
                                      backgroundColor: '#fafafa',
                                      borderRadius: '4px',
                                      border: '1px solid #f0f0f0',
                                      marginBottom: 12,
                                    }}
                                  >
                                    {chunk.content || ''}
                                  </div>
                                  
                                  {/* 底部元数据 */}
                                  <div style={{
                                    display: 'flex',
                                    justifyContent: 'space-between',
                                    alignItems: 'center',
                                    paddingTop: 12,
                                    borderTop: '1px solid #f0f0f0',
                                  }}>
                                    <Space size="small">
                                      <FileTextOutlined style={{ color: '#1890ff', fontSize: 14 }} />
                                      <Text style={{ fontSize: 12 }}>
                                        {sourceFile}
                                      </Text>
                                    </Space>
                                    <Text strong style={{ fontSize: 12, color: '#000' }}>
                                      字符 {contentLength}
                                    </Text>
                                  </div>
                                </Card>
                              </Col>
                            );
                          })}
                      </Row>
                      
                      {/* 分页控件 */}
                      <div style={{ 
                        marginTop: 24, 
                        display: 'flex', 
                        justifyContent: 'space-between', 
                        alignItems: 'center' 
                      }}>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          共 {loadResult.chunks.length} 个切片
                        </Text>
                        <Pagination
                          current={currentPage}
                          pageSize={pageSize}
                          total={loadResult.chunks.length}
                          showSizeChanger
                          showQuickJumper
                          showTotal={(total, range) => `第 ${range[0]}-${range[1]} 条，共 ${total} 条`}
                          onChange={(page) => setCurrentPage(page)}
                          pageSizeOptions={['20', '40', '60', '100']}
                          onShowSizeChange={(current, size) => {
                            setPageSize(size);
                            setCurrentPage(1);
                          }}
                        />
                      </div>
                    </>
                  ) : (
                    <Empty description="暂无文档块" />
                  )}
                </div>
              </Space>
            ) : (
              <Empty 
                description={
                  <Space direction="vertical">
                    <Text type="secondary">暂无加载结果</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      请在上传文件并完成配置后点击"开始加载"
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

export default DocumentLoad;
