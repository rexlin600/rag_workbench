import {
    CheckCircleOutlined,
    CloseCircleOutlined,
    CodeOutlined,
    DeleteOutlined,
    EditOutlined,
    FileExcelOutlined,
    FileImageOutlined,
    FileMarkdownOutlined,
    FileOutlined,
    FilePdfOutlined,
    FilePptOutlined,
    FileTextOutlined,
    FileWordOutlined,
    FolderOpenOutlined,
    PlusOutlined,
    SaveOutlined,
    SettingOutlined,
    SoundOutlined,
    VideoCameraOutlined
} from '@ant-design/icons';
import {
    Button,
    Card,
    Col,
    Divider,
    Input,
    InputNumber,
    Layout,
    message,
    Row,
    Select,
    Space,
    Switch,
    Tag,
    Tree,
    Typography
} from 'antd';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { configAPI } from '../../api';

const { Title, Text } = Typography;
const { Sider, Content } = Layout;

const LoadingConfig = () => {
  const [loadingConfig, setLoadingConfig] = useState(null);
  const [loading, setLoading] = useState(false);
  const [selectedLoader, setSelectedLoader] = useState(null);
  const [expandedKeys, setExpandedKeys] = useState([]);
  const [editingStates, setEditingStates] = useState({});

  // 获取文档类型图标
  const getFileTypeIcon = (fileType) => {
    const iconMap = {
      'txt': <FileTextOutlined />,
      'markdown': <FileMarkdownOutlined />,
      'pdf': <FilePdfOutlined />,
      'doc': <FileWordOutlined />,
      'ppt': <FilePptOutlined />,
      'excel': <FileExcelOutlined />,
      'csv': <FileExcelOutlined />,
      'json': <CodeOutlined />,
      'xml': <CodeOutlined />,
      'yaml': <CodeOutlined />,
      'toml': <CodeOutlined />,
      'png': <FileImageOutlined />,
      'jpg': <FileImageOutlined />,
      'gif': <FileImageOutlined />,
      'mp3': <SoundOutlined />,
      'flac': <SoundOutlined />,
      'mp4': <VideoCameraOutlined />,
      'avi': <VideoCameraOutlined />,
      'mov': <VideoCameraOutlined />,
      'mkv': <VideoCameraOutlined />,
      'flv': <VideoCameraOutlined />,
    };
    return iconMap[fileType] || <FileOutlined />;
  };

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const loadingRes = await configAPI.getLoadingConfig(true); // 包含已禁用的
      setLoadingConfig(loadingRes || {});
      
      // 默认选中第一个加载器
      if (loadingRes?.loaders?.length > 0) {
        setSelectedLoader(loadingRes.loaders[0].id || loadingRes.loaders[0].name);
      }
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // 当加载器列表变化时，更新选中项
  useEffect(() => {
    if (!selectedLoader && loadingConfig?.loaders?.length > 0) {
      setSelectedLoader(loadingConfig.loaders[0].id || loadingConfig.loaders[0].name);
    }
  }, [loadingConfig, selectedLoader]);

  // 构建加载器分类数据（根据新格式：document_loaders）
  const loaderCategories = useMemo(() => {
    if (!loadingConfig?.document_loaders) return [];
    
    const categories = {};
    
    // 从 document_loaders 中提取所有加载器，按文件类型分类
    loadingConfig.document_loaders.forEach(fileTypeConfig => {
      const fileType = fileTypeConfig.file_type;
      const displayName = fileTypeConfig.display_name || fileType;
      const loaders = fileTypeConfig.loaders || [];
      
      if (!categories[displayName]) {
        categories[displayName] = [];
      }
      
      loaders.forEach(loader => {
        categories[displayName].push({
          ...loader,
          file_type: fileType,
          file_type_display_name: displayName,
        });
      });
    });
    
    return Object.entries(categories)
      .filter(([_, loaders]) => loaders.length > 0)
      .map(([category, loaders]) => ({
        category,
        loaders: loaders.sort((a, b) => (a.display_name || a.id || '').localeCompare(b.display_name || b.id || '')),
      }));
  }, [loadingConfig]);

  // 构建加载器分类树数据
  const loaderTreeData = useMemo(() => {
    if (!loaderCategories) return [];
    
    return loaderCategories.map(category => ({
      title: (
        <Space>
          <span>{category.category}</span>
          <Tag color="blue" style={{ margin: 0 }}>{category.loaders.length}</Tag>
        </Space>
      ),
      key: `loader-category-${category.category}`,
      children: category.loaders.map(loader => {
        const isEnabled = loader.enable !== false;
        return {
          title: (
            <Space>
              {isEnabled ? (
                <CheckCircleOutlined style={{ color: '#52c41a', fontSize: 14 }} />
              ) : (
                <CloseCircleOutlined style={{ color: '#d9d9d9', fontSize: 14 }} />
              )}
              <span>{loader.name || loader.id}</span>
            </Space>
          ),
          key: `loader-${loader.id || loader.name}`,
          loaderName: loader.id || loader.name,
        };
      }),
    }));
  }, [loaderCategories]);

  const handleToggleLoader = async (loaderName, enabled, fileType) => {
    try {
      const apiCall = enabled 
        ? configAPI.enableLoader 
        : configAPI.disableLoader;
      
      await apiCall({
        loader_name: loaderName,
        file_type: fileType,  // 传递文件类型
      });
      
      // 更新本地状态
      setLoadingConfig(prev => {
        const updated = { ...prev };
        if (updated.document_loaders) {
          updated.document_loaders = updated.document_loaders.map(fileTypeConfig => {
            if (fileTypeConfig.file_type === fileType) {
              return {
                ...fileTypeConfig,
                loaders: fileTypeConfig.loaders.map(loader => {
                  if (loader.id === loaderName) {
                    return { ...loader, enable: enabled };
                  }
                  return loader;
                }),
              };
            }
            return fileTypeConfig;
          });
        }
        return updated;
      });
      
      message.success(`${enabled ? '启用' : '禁用'}成功`);
    } catch (error) {
      message.error(`${enabled ? '启用' : '禁用'}失败: ${error.message}`);
    }
  };

  const handleStartEdit = (loaderId, splitterId, defaultParams, isLoader = false) => {
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    setEditingStates(prev => ({
      ...prev,
      [key]: {
        editing: true,
        params: defaultParams ? { ...defaultParams } : {},
        newParamKey: '',
        newParamValue: '',
        newParamType: 'string',
        addingNestedParam: {}, // 用于跟踪嵌套对象中添加属性的状态
      },
    }));
  };

  const handleCancelEdit = (loaderId, splitterId, isLoader = false) => {
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    setEditingStates(prev => {
      const newState = { ...prev };
      delete newState[key];
      return newState;
    });
  };

  // 更新嵌套对象中的值
  const updateNestedValue = (obj, path, value) => {
    const keys = path.split('.');
    const newObj = { ...obj };
    let current = newObj;
    
    for (let i = 0; i < keys.length - 1; i++) {
      const key = keys[i];
      if (!(key in current) || typeof current[key] !== 'object' || current[key] === null || Array.isArray(current[key])) {
        current[key] = {};
      } else {
        current[key] = { ...current[key] };
      }
      current = current[key];
    }
    
    const lastKey = keys[keys.length - 1];
    if (value === undefined || value === null) {
      delete current[lastKey];
    } else {
      current[lastKey] = value;
    }
    
    return newObj;
  };

  // 获取嵌套对象中的值
  const getNestedValue = (obj, path) => {
    const keys = path.split('.');
    let current = obj;
    for (const key of keys) {
      if (current === null || current === undefined || typeof current !== 'object') {
        return undefined;
      }
      current = current[key];
    }
    return current;
  };

  const handleParamChange = (loaderId, splitterId, paramKey, value, isLoader = false, nestedPath = null) => {
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    setEditingStates(prev => {
      const currentState = prev[key] || { editing: true, params: {} };
      const currentParams = currentState.params || {};
      
      let newParams;
      if (nestedPath) {
        // 处理嵌套路径，如 csv_args.delimiter
        const fullPath = `${nestedPath}.${paramKey}`;
        newParams = updateNestedValue(currentParams, fullPath, value);
      } else {
        // 处理顶层参数
        newParams = {
          ...currentParams,
          [paramKey]: value,
        };
      }
      
      return {
        ...prev,
        [key]: {
          ...currentState,
          editing: true,
          params: newParams,
        },
      };
    });
  };

  const handleDeleteParam = (loaderId, splitterId, paramKey, isLoader = false, nestedPath = null) => {
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    setEditingStates(prev => {
      const currentParams = prev[key].params || {};
      let newParams;
      
      if (nestedPath) {
        // 处理嵌套路径
        const fullPath = `${nestedPath}.${paramKey}`;
        newParams = updateNestedValue(currentParams, fullPath, undefined);
      } else {
        // 处理顶层参数
        newParams = { ...currentParams };
        delete newParams[paramKey];
      }
      
      return {
        ...prev,
        [key]: {
          ...prev[key],
          params: newParams,
        },
      };
    });
  };

  const handleAddParam = (loaderId, splitterId, isLoader = false, nestedPath = null) => {
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    const editingState = editingStates[key];
    
    // 如果是嵌套对象添加属性
    if (nestedPath !== null) {
      const nestedKey = `nested-${nestedPath}`;
      const nestedState = editingState.addingNestedParam?.[nestedKey] || {};
      
      if (!nestedState.newParamKey || !nestedState.newParamKey.trim()) {
        message.warning('请输入属性名称');
        return;
      }

      const paramKey = nestedState.newParamKey.trim();
      
      // 获取嵌套对象
      const nestedObj = getNestedValue(editingState.params, nestedPath);
      if (nestedObj && nestedObj[paramKey] !== undefined) {
        message.warning('属性名已存在');
        return;
      }

      let paramValue = nestedState.newParamValue || '';
      
      // 嵌套对象中的属性默认是字符串类型
      if (nestedState.newParamType === 'number') {
        paramValue = Number(paramValue);
        if (isNaN(paramValue)) {
          message.warning('请输入有效的数字');
          return;
        }
      } else if (nestedState.newParamType === 'array') {
        try {
          paramValue = JSON.parse(paramValue);
          if (!Array.isArray(paramValue)) {
            message.warning('请输入有效的数组格式，例如: ["#", "##"]');
            return;
          }
        } catch {
          message.warning('请输入有效的数组格式，例如: ["#", "##"]');
          return;
        }
      } else if (nestedState.newParamType === 'object') {
        if (!paramValue || paramValue.trim() === '') {
          paramValue = {};
        } else {
          try {
            paramValue = JSON.parse(paramValue);
            if (typeof paramValue !== 'object' || Array.isArray(paramValue)) {
              message.warning('请输入有效的对象格式，例如: {"key": "value"}');
              return;
            }
          } catch {
            message.warning('请输入有效的对象格式，例如: {"key": "value"}');
            return;
          }
        }
      }

      // 更新嵌套对象
      const fullPath = `${nestedPath}.${paramKey}`;
      const newParams = updateNestedValue(editingState.params, fullPath, paramValue);

      setEditingStates(prev => ({
        ...prev,
        [key]: {
          ...prev[key],
          params: newParams,
          addingNestedParam: {
            ...(prev[key]?.addingNestedParam || {}),
            [nestedKey]: {
              newParamKey: '',
              newParamValue: '',
              newParamType: 'string',
            },
          },
        },
      }));
      
      message.success('属性已添加');
      return;
    }
    
    // 顶层参数添加逻辑
    if (!editingState.newParamKey || !editingState.newParamKey.trim()) {
      message.warning('请输入参数名称');
      return;
    }

    const paramKey = editingState.newParamKey.trim();
    
    if (editingState.params[paramKey] !== undefined) {
      message.warning('参数名已存在');
      return;
    }

    let paramValue = editingState.newParamValue;
    
    if (editingState.newParamType === 'number') {
      paramValue = Number(paramValue);
      if (isNaN(paramValue)) {
        message.warning('请输入有效的数字');
        return;
      }
    } else if (editingState.newParamType === 'array') {
      try {
        paramValue = JSON.parse(paramValue);
        if (!Array.isArray(paramValue)) {
          message.warning('请输入有效的数组格式，例如: ["#", "##"]');
          return;
        }
      } catch {
        message.warning('请输入有效的数组格式，例如: ["#", "##"]');
        return;
      }
    } else if (editingState.newParamType === 'object') {
      if (!paramValue || paramValue.trim() === '') {
        // 如果没有输入值，创建一个空对象
        paramValue = {};
      } else {
        try {
          paramValue = JSON.parse(paramValue);
          if (typeof paramValue !== 'object' || Array.isArray(paramValue)) {
            message.warning('请输入有效的对象格式，例如: {"key": "value"}');
            return;
          }
        } catch {
          message.warning('请输入有效的对象格式，例如: {"key": "value"}');
          return;
        }
      }
    }

    setEditingStates(prev => ({
      ...prev,
      [key]: {
        ...prev[key],
        params: {
          ...prev[key].params,
          [paramKey]: paramValue,
        },
        newParamKey: '',
        newParamValue: '',
        newParamType: 'string',
      },
    }));
    
    message.success('参数已添加');
  };

  const handleSaveLoaderParams = async (loaderId, fileType) => {
    const key = `loader-${loaderId}`;
    const editingState = editingStates[key];
    
    if (!editingState) {
      message.warning('没有可保存的参数');
      return;
    }

    const paramsToSave = editingState.params !== undefined ? editingState.params : {};

    try {
      await configAPI.updateLoaderParams({
        loader_name: loaderId,
        loader_params: paramsToSave,
        file_type: fileType,  // 传递文件类型
      });

      // 更新本地状态 - 更新 document_loaders 中的 params
      setLoadingConfig(prev => {
        const updated = { ...prev };
        if (updated.document_loaders) {
          updated.document_loaders = updated.document_loaders.map(fileTypeConfig => {
            if (fileTypeConfig.file_type === fileType) {
              return {
                ...fileTypeConfig,
                loaders: fileTypeConfig.loaders.map(loader => {
                  if (loader.id === loaderId) {
                    return { ...loader, params: { ...paramsToSave } };
                  }
                  return loader;
                }),
              };
            }
            return fileTypeConfig;
          });
        }
        return updated;
      });

      handleCancelEdit(loaderId, null, true);
      message.success('保存成功');
    } catch (error) {
      message.error(`保存失败: ${error.message}`);
    }
  };

  const handleSaveSplitterParams = async (splitterId, fileType) => {
    const key = `splitter-${splitterId}`;
    const editingState = editingStates[key];
    
    if (!editingState) {
      message.warning('没有可保存的参数');
      return;
    }

    const paramsToSave = editingState.params !== undefined ? editingState.params : {};

    try {
      await configAPI.updateSplitterParams({
        splitter_id: splitterId,
        splitter_params: paramsToSave,
        file_type: fileType,  // 传递文件类型
      });

      // 更新本地状态 - 更新 document_loaders 中特定文件类型的 splitters 参数
      setLoadingConfig(prev => {
        const updated = { ...prev };
        if (updated.document_loaders) {
          updated.document_loaders = updated.document_loaders.map(fileTypeConfig => {
            if (fileTypeConfig.file_type === fileType) {
              return {
                ...fileTypeConfig,
                splitters: fileTypeConfig.splitters.map(splitter => {
                  if (splitter.id === splitterId) {
                    return { ...splitter, params: { ...paramsToSave } };
                  }
                  return splitter;
                }),
              };
            }
            return fileTypeConfig;
          });
        }
        return updated;
      });

      handleCancelEdit(null, splitterId, false);
      message.success('保存成功');
    } catch (error) {
      message.error(`保存失败: ${error.message}`);
    }
  };

  const handleSaveParams = async (loaderId, splitterId, fileType) => {
    // 调用新的 splitter 参数更新接口，传递 file_type
    return handleSaveSplitterParams(splitterId, fileType);
  };

  // 递归渲染嵌套对象参数
  const renderNestedParams = (loaderId, splitterId, obj, isLoader, nestedPath = null, level = 0, paramComments = {}) => {
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) {
      return null;
    }

    // 获取编辑状态
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    const editingState = editingStates[key];
    const nestedKey = nestedPath ? `nested-${nestedPath}` : null;
    const nestedAddingState = nestedKey && editingState?.addingNestedParam?.[nestedKey] ? editingState.addingNestedParam[nestedKey] : null;
    const isAddingNested = nestedAddingState !== null;

    // 更新嵌套添加状态的辅助函数
    const updateNestedAddingState = (updates) => {
      setEditingStates(prev => ({
        ...prev,
        [key]: {
          ...prev[key],
          addingNestedParam: {
            ...(prev[key]?.addingNestedParam || {}),
            [nestedKey]: {
              ...(prev[key]?.addingNestedParam?.[nestedKey] || {
                newParamKey: '',
                newParamValue: '',
                newParamType: 'string',
              }),
              ...updates,
            },
          },
        },
      }));
    };

    return (
      <div style={{ marginLeft: level * 20, borderLeft: level > 0 ? '2px solid #e8e8e8' : 'none', paddingLeft: level > 0 ? 12 : 0 }}>
        {Object.entries(obj).map(([paramKey, paramValue]) => {
          const isNumber = typeof paramValue === 'number';
          const isArray = Array.isArray(paramValue);
          const isObject = typeof paramValue === 'object' && paramValue !== null && !Array.isArray(paramValue);
          const currentPath = nestedPath ? `${nestedPath}.${paramKey}` : paramKey;
          // 获取当前参数的注释
          const comment = paramComments[currentPath] || paramComments[paramKey];

          return (
            <div key={paramKey} style={{ marginBottom: 8 }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
                <div style={{ width: 120 }}>
                  <Text style={{ fontSize: 12, marginTop: 4, display: 'block' }}>
                    {level > 0 ? '└─ ' : ''}{paramKey}:
                  </Text>
                  {comment && (
                    <Text type="secondary" style={{ fontSize: 11, display: 'block', marginTop: 2, color: '#8c8c8c' }}>
                      {comment}
                    </Text>
                  )}
                </div>
                <div style={{ flex: 1 }}>
                  {isNumber ? (
                    <InputNumber
                      value={paramValue}
                      onChange={(value) => handleParamChange(loaderId, splitterId, paramKey, value, isLoader, nestedPath)}
                      style={{ width: 150 }}
                      min={0}
                    />
                  ) : isArray ? (
                    <Input
                      value={JSON.stringify(paramValue)}
                      onChange={(e) => {
                        const inputValue = e.target.value.trim();
                        try {
                          const parsed = JSON.parse(inputValue);
                          if (Array.isArray(parsed)) {
                            handleParamChange(loaderId, splitterId, paramKey, parsed, isLoader, nestedPath);
                          }
                        } catch (error) {
                          // 允许继续编辑
                        }
                      }}
                      onBlur={(e) => {
                        const inputValue = e.target.value.trim();
                        if (inputValue === '') {
                          handleParamChange(loaderId, splitterId, paramKey, [], isLoader, nestedPath);
                          return;
                        }
                        try {
                          const parsed = JSON.parse(inputValue);
                          if (Array.isArray(parsed)) {
                            handleParamChange(loaderId, splitterId, paramKey, parsed, isLoader, nestedPath);
                          } else {
                            message.warning('请输入有效的数组格式，例如: ["#", "##"]');
                            handleParamChange(loaderId, splitterId, paramKey, paramValue, isLoader, nestedPath);
                          }
                        } catch (error) {
                          message.warning('请输入有效的数组格式，例如: ["#", "##"]');
                          handleParamChange(loaderId, splitterId, paramKey, paramValue, isLoader, nestedPath);
                        }
                      }}
                      placeholder='例如: ["#", "##"]'
                      style={{ width: 200 }}
                    />
                  ) : isObject ? (
                    <div style={{ 
                      border: '1px solid #d9d9d9', 
                      borderRadius: 4, 
                      padding: 8, 
                      backgroundColor: '#fafafa',
                      marginTop: 4
                    }}>
                      {renderNestedParams(loaderId, splitterId, paramValue, isLoader, currentPath, level + 1, paramComments)}
                      <div style={{ marginTop: 8 }}>
                        {(() => {
                          // 检查当前对象是否正在添加属性
                          const currentNestedKey = `nested-${currentPath}`;
                          const currentNestedAddingState = editingState?.addingNestedParam?.[currentNestedKey];
                          const isCurrentAdding = currentNestedAddingState !== null && currentNestedAddingState !== undefined;
                          
                          // 更新当前对象添加状态的辅助函数
                          const updateCurrentNestedAddingState = (updates) => {
                            setEditingStates(prev => ({
                              ...prev,
                              [key]: {
                                ...prev[key],
                                addingNestedParam: {
                                  ...(prev[key]?.addingNestedParam || {}),
                                  [currentNestedKey]: {
                                    ...(prev[key]?.addingNestedParam?.[currentNestedKey] || {
                                      newParamKey: '',
                                      newParamValue: '',
                                      newParamType: 'string',
                                    }),
                                    ...updates,
                                  },
                                },
                              },
                            }));
                          };
                          
                          return !isCurrentAdding ? (
                            <Button
                              type="link"
                              size="small"
                              icon={<PlusOutlined />}
                              onClick={() => {
                                // 开始添加嵌套属性
                                setEditingStates(prev => ({
                                  ...prev,
                                  [key]: {
                                    ...prev[key],
                                    addingNestedParam: {
                                      ...(prev[key]?.addingNestedParam || {}),
                                      [currentNestedKey]: {
                                        newParamKey: '',
                                        newParamValue: '',
                                        newParamType: 'string',
                                      },
                                    },
                                  },
                                }));
                              }}
                            >
                              添加属性
                            </Button>
                          ) : (
                            <div style={{ 
                              padding: '8px', 
                              backgroundColor: '#fff', 
                              borderRadius: '4px',
                              border: '1px dashed #d9d9d9'
                            }}>
                              <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 8 }}>
                                添加新属性
                              </Text>
                              <Space direction="vertical" size="small" style={{ width: '100%' }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                  <Text style={{ width: 80, fontSize: 12 }}>属性名:</Text>
                                  <Input
                                    value={currentNestedAddingState.newParamKey || ''}
                                    onChange={(e) => {
                                      updateCurrentNestedAddingState({ newParamKey: e.target.value });
                                    }}
                                    placeholder="例如: delimiter"
                                    style={{ width: 150 }}
                                    size="small"
                                  />
                                </div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                  <Text style={{ width: 80, fontSize: 12 }}>类型:</Text>
                                  <Select
                                    value={currentNestedAddingState.newParamType || 'string'}
                                    onChange={(value) => {
                                      updateCurrentNestedAddingState({ newParamType: value, newParamValue: '' });
                                    }}
                                    style={{ width: 100 }}
                                    size="small"
                                  >
                                    <Select.Option value="string">字符串</Select.Option>
                                    <Select.Option value="number">数字</Select.Option>
                                    <Select.Option value="array">数组</Select.Option>
                                    <Select.Option value="object">对象</Select.Option>
                                  </Select>
                                </div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                  <Text style={{ width: 80, fontSize: 12 }}>属性值:</Text>
                                  {currentNestedAddingState.newParamType === 'number' ? (
                                    <InputNumber
                                      value={currentNestedAddingState.newParamValue ? Number(currentNestedAddingState.newParamValue) : undefined}
                                      onChange={(value) => {
                                        updateCurrentNestedAddingState({
                                          newParamValue: value !== null && value !== undefined ? String(value) : '',
                                        });
                                      }}
                                      style={{ width: 120 }}
                                      size="small"
                                      min={0}
                                    />
                                  ) : currentNestedAddingState.newParamType === 'array' ? (
                                    <Input
                                      value={currentNestedAddingState.newParamValue || ''}
                                      onChange={(e) => {
                                        updateCurrentNestedAddingState({ newParamValue: e.target.value });
                                      }}
                                      placeholder='例如: ["#", "##"]'
                                      style={{ width: 150 }}
                                      size="small"
                                    />
                                  ) : currentNestedAddingState.newParamType === 'object' ? (
                                    <Input
                                      value={currentNestedAddingState.newParamValue || ''}
                                      onChange={(e) => {
                                        updateCurrentNestedAddingState({ newParamValue: e.target.value });
                                      }}
                                      placeholder='例如: {"key": "value"}'
                                      style={{ width: 150 }}
                                      size="small"
                                    />
                                  ) : (
                                    <Input
                                      value={currentNestedAddingState.newParamValue || ''}
                                      onChange={(e) => {
                                        updateCurrentNestedAddingState({ newParamValue: e.target.value });
                                      }}
                                      placeholder="例如: ,"
                                      style={{ width: 150 }}
                                      size="small"
                                    />
                                  )}
                                  <Button
                                    type="primary"
                                    size="small"
                                    icon={<PlusOutlined />}
                                    onClick={() => handleAddParam(loaderId, splitterId, isLoader, currentPath)}
                                  >
                                    添加
                                  </Button>
                                  <Button
                                    size="small"
                                    onClick={() => {
                                      setEditingStates(prev => ({
                                        ...prev,
                                        [key]: {
                                          ...prev[key],
                                          addingNestedParam: {
                                            ...(prev[key]?.addingNestedParam || {}),
                                            [currentNestedKey]: undefined,
                                          },
                                        },
                                      }));
                                    }}
                                  >
                                    取消
                                  </Button>
                                </div>
                              </Space>
                            </div>
                          );
                        })()}
                      </div>
                    </div>
                  ) : (
                    <Input
                      value={String(paramValue)}
                      onChange={(e) => handleParamChange(loaderId, splitterId, paramKey, e.target.value, isLoader, nestedPath)}
                      style={{ width: 200 }}
                    />
                  )}
                </div>
                <Button
                  type="link"
                  danger
                  size="small"
                  icon={<DeleteOutlined />}
                  onClick={() => handleDeleteParam(loaderId, splitterId, paramKey, isLoader, nestedPath)}
                  style={{ marginTop: 4 }}
                >
                  删除
                </Button>
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  // 渲染参数编辑（通用函数，支持加载器和切分器）
  const renderParams = (loaderId, splitterId, defaultParams, isLoader = false, paramComments = {}) => {
    let key;
    if (isLoader) {
      key = `loader-${loaderId}`;
    } else if (splitterId) {
      key = `splitter-${splitterId}`;
    } else {
      key = `${loaderId}-${splitterId}`;
    }
    const editingState = editingStates[key];
    const isEditing = editingState?.editing;
    const params = isEditing ? editingState.params : (defaultParams || {});
    
    // 用于更新状态的辅助函数
    const updateEditingState = (updates) => {
      setEditingStates(prev => ({
        ...prev,
        [key]: {
          ...prev[key],
          ...updates,
        },
      }));
    };

    if (isEditing) {
      return (
        <Space direction="vertical" size="small" style={{ width: '100%' }}>
          {renderNestedParams(loaderId, splitterId, params, isLoader, null, 0, paramComments)}
          
          <div style={{ 
            marginTop: 8, 
            padding: '8px', 
            backgroundColor: '#f5f5f5', 
            borderRadius: '4px',
            border: '1px dashed #d9d9d9'
          }}>
            <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 8 }}>
              添加新参数
            </Text>
            <Space direction="vertical" size="small" style={{ width: '100%' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Text style={{ width: 100, fontSize: 12 }}>参数名:</Text>
                <Input
                  value={editingState.newParamKey || ''}
                  onChange={(e) => {
                    updateEditingState({ newParamKey: e.target.value });
                  }}
                  placeholder="例如: headers_to_split_on"
                  style={{ width: 180 }}
                />
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Text style={{ width: 100, fontSize: 12 }}>类型:</Text>
                <Select
                  value={editingState.newParamType || 'string'}
                  onChange={(value) => {
                    updateEditingState({ newParamType: value, newParamValue: '' });
                  }}
                  style={{ width: 100 }}
                  size="small"
                >
                  <Select.Option value="string">字符串</Select.Option>
                  <Select.Option value="number">数字</Select.Option>
                  <Select.Option value="array">数组</Select.Option>
                  <Select.Option value="object">对象</Select.Option>
                </Select>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Text style={{ width: 100, fontSize: 12 }}>参数值:</Text>
                {editingState.newParamType === 'number' ? (
                  <InputNumber
                    value={editingState.newParamValue ? Number(editingState.newParamValue) : undefined}
                    onChange={(value) => {
                      updateEditingState({
                        newParamValue: value !== null && value !== undefined ? String(value) : '',
                      });
                    }}
                    style={{ width: 150 }}
                    min={0}
                  />
                ) : editingState.newParamType === 'array' ? (
                  <Input
                    value={editingState.newParamValue || ''}
                    onChange={(e) => {
                      updateEditingState({ newParamValue: e.target.value });
                    }}
                    placeholder='例如: ["##"] 或 ["#", "##"]'
                    style={{ width: 200 }}
                  />
                ) : editingState.newParamType === 'object' ? (
                  <Input
                    value={editingState.newParamValue || ''}
                    onChange={(e) => {
                      updateEditingState({ newParamValue: e.target.value });
                    }}
                    placeholder='例如: {"key": "value"}'
                    style={{ width: 200 }}
                  />
                ) : (
                  <Input
                    value={editingState.newParamValue || ''}
                    onChange={(e) => {
                      updateEditingState({ newParamValue: e.target.value });
                    }}
                    placeholder="例如: ##"
                    style={{ width: 200 }}
                  />
                )}
                <Button
                  type="primary"
                  size="small"
                  icon={<PlusOutlined />}
                  onClick={() => handleAddParam(loaderId, splitterId, isLoader)}
                >
                  添加
                </Button>
              </div>
            </Space>
          </div>
          
        </Space>
      );
    }

    // 递归渲染嵌套对象的显示
    const renderNestedDisplay = (obj, level = 0) => {
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) {
        return <Text>{Array.isArray(obj) ? JSON.stringify(obj) : String(obj)}</Text>;
      }

      return (
        <div style={{ marginLeft: level * 16 }}>
          {Object.entries(obj).map(([key, value]) => {
            const isObject = typeof value === 'object' && value !== null && !Array.isArray(value);
            return (
              <div key={key} style={{ marginBottom: 4 }}>
                <Text style={{ fontSize: 12 }}>
                  <Tag color="orange" style={{ marginRight: 4 }}>
                    {key}:
                  </Tag>
                  {isObject ? (
                    <div style={{ marginTop: 4, marginLeft: 16 }}>
                      {renderNestedDisplay(value, level + 1)}
                    </div>
                  ) : (
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      {Array.isArray(value) ? JSON.stringify(value) : String(value)}
                    </Text>
                  )}
                </Text>
              </div>
            );
          })}
        </div>
      );
    };

    return (
      <div>
        {params && Object.keys(params).length > 0 ? (
          <div>
            {renderNestedDisplay(params)}
          </div>
        ) : (
          <Text type="secondary" style={{ fontSize: 12 }}>暂无参数</Text>
        )}
      </div>
    );
  };

  // 渲染加载器视图（根据新格式：document_loaders）
  const renderLoaderView = () => {
    // 从 document_loaders 中查找选中的加载器
    let selectedLoaderConfig = null;
    let fileTypeConfig = null;
    
    if (loadingConfig?.document_loaders) {
      for (const ftConfig of loadingConfig.document_loaders) {
        const loader = ftConfig.loaders?.find(l => l.id === selectedLoader);
        if (loader) {
          selectedLoaderConfig = loader;
          fileTypeConfig = ftConfig;
          break;
        }
      }
    }
    
    if (!selectedLoaderConfig || !fileTypeConfig) {
      return (
        <Card>
          <Text type="secondary">请从左侧选择加载器</Text>
        </Card>
      );
    }

    const fileType = fileTypeConfig.file_type;
    const fileTypeDisplayName = fileTypeConfig.display_name || fileType;
    const splitters = fileTypeConfig.splitters || [];
    
    // 创建切分器映射（从 text_splitters 获取模板信息）
    const splitterMap = {};
    const textSplitters = loadingConfig.text_splitters || loadingConfig.splitters || [];
    textSplitters.forEach(splitter => {
      splitterMap[splitter.id] = splitter;
    });
    
    // 获取第一个切分器作为推荐（通常是第一个）
    const recommendedSplitter = splitters.length > 0 ? splitters[0] : null;
    // 合并模板参数和文件类型特定参数
    const recommendedSplitterInfo = recommendedSplitter 
      ? {
          id: recommendedSplitter.id,
          name: splitterMap[recommendedSplitter.id]?.display_name || recommendedSplitter.id,
          desc: splitterMap[recommendedSplitter.id]?.description || '',
          params: {
            ...(splitterMap[recommendedSplitter.id]?.template_params || {}),
            ...(recommendedSplitter.params || {}),
          },
        }
      : null;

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
              <SettingOutlined style={{ color: '#1890ff' }} />
              <span>加载器分类</span>
            </Space>
          </div>
          <div style={{ padding: '12px', maxHeight: 'calc(100vh - 300px)', overflowY: 'auto' }}>
            <Tree
              selectedKeys={selectedLoader ? [`loader-${selectedLoader}`] : []}
              expandedKeys={expandedKeys}
              onExpand={setExpandedKeys}
              onSelect={(keys, info) => {
                const key = keys[0];
                if (!key) return;
                
                // 如果点击的是分类项，切换展开状态
                if (key.startsWith('loader-category-')) {
                  const categoryKey = key;
                  if (expandedKeys.includes(categoryKey)) {
                    setExpandedKeys(expandedKeys.filter(k => k !== categoryKey));
                  } else {
                    setExpandedKeys([...expandedKeys, categoryKey]);
                  }
                } else if (key.startsWith('loader-')) {
                  setSelectedLoader(key.replace('loader-', ''));
                }
              }}
              treeData={loaderTreeData}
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
                    ...(selectedLoader === nodeData.loaderName ? {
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
              {getFileTypeIcon(fileType)}
              <span style={{ marginLeft: 8 }}>{selectedLoaderConfig.display_name || selectedLoaderConfig.id}</span>
            </Title>
            
            <Space direction="vertical" size="middle" style={{ width: '100%', marginBottom: 24 }}>
              <Row gutter={16} align="middle">
                <Col>
                  <Space>
                    <Text strong>状态: </Text>
                    <Switch
                      checked={selectedLoaderConfig.enable !== false}
                      onChange={(checked) => handleToggleLoader(selectedLoader, checked, fileType)}
                      checkedChildren="已启用"
                      unCheckedChildren="已禁用"
                    />
                    {selectedLoaderConfig.enable !== false ? (
                      <Tag icon={<CheckCircleOutlined />} color="success">已启用</Tag>
                    ) : (
                      <Tag icon={<CloseCircleOutlined />}>已禁用</Tag>
                    )}
                  </Space>
                </Col>
              </Row>
              <Space>
                <Text strong>文件类型: </Text>
                <Tag icon={getFileTypeIcon(fileType)}>{fileTypeDisplayName}</Tag>
              </Space>
              {selectedLoaderConfig.class_path && (
                <Space>
                  <Text strong>类路径: </Text>
                  <Tag>{selectedLoaderConfig.class_path}</Tag>
                </Space>
              )}
              {selectedLoaderConfig.description && (
                <div>
                  <Text strong>描述: </Text>
                  <Text type="secondary">{selectedLoaderConfig.description}</Text>
                </div>
              )}
            </Space>

            <Divider />

            <Title level={4}>加载器参数</Title>
            <Card style={{ marginBottom: 24 }}>
              <Row gutter={16}>
                <Col span={19}>
                  <div>
                    {renderParams(
                      selectedLoaderConfig.id || selectedLoaderConfig.name,
                      null,
                      selectedLoaderConfig.params || {},
                      true,
                      selectedLoaderConfig.param_comments || {}
                    )}
                  </div>
                </Col>
                <Col span={5} style={{ textAlign: 'right', minWidth: 140 }}>
                  <Space direction="vertical" size="small" style={{ width: '100%' }}>
                    {!editingStates[`loader-${selectedLoaderConfig.id || selectedLoaderConfig.name}`]?.editing ? (
                      <Button
                        size="small"
                        icon={<EditOutlined />}
                        block
                        onClick={() => handleStartEdit(
                          selectedLoaderConfig.id || selectedLoaderConfig.name,
                          null,
                          selectedLoaderConfig.params || {},
                          true
                        )}
                        style={{
                          borderRadius: '6px',
                          height: '32px',
                          fontWeight: 500,
                        }}
                      >
                        编辑参数
                      </Button>
                    ) : (
                      <Space direction="vertical" size="small" style={{ width: '100%' }}>
                        <Button
                          size="small"
                          type="primary"
                          icon={<SaveOutlined />}
                          block
                          onClick={() => handleSaveLoaderParams(
                            selectedLoaderConfig.id || selectedLoaderConfig.name,
                            fileType
                          )}
                          style={{
                            borderRadius: '6px',
                            height: '32px',
                            fontWeight: 500,
                          }}
                        >
                          保存
                        </Button>
                        <Button
                          size="small"
                          block
                          onClick={() => handleCancelEdit(
                            selectedLoaderConfig.id || selectedLoaderConfig.name,
                            null,
                            true
                          )}
                          style={{
                            borderRadius: '6px',
                            height: '32px',
                          }}
                        >
                          取消
                        </Button>
                      </Space>
                    )}
                  </Space>
                </Col>
              </Row>
            </Card>

            <Divider />

            <Title level={4}>支持的文件扩展名</Title>
            
            {fileTypeConfig.extensions && fileTypeConfig.extensions.length > 0 ? (
              <Space wrap style={{ marginBottom: 24 }}>
                {fileTypeConfig.extensions.map(ext => (
                  <Tag key={ext} icon={getFileTypeIcon(fileType)}>
                    {ext}
                  </Tag>
                ))}
              </Space>
            ) : (
              <Card>
                <Text type="secondary">该文件类型暂无扩展名配置</Text>
              </Card>
            )}

            <Divider />

            <Title level={4}>推荐的切分策略</Title>
            
                      {recommendedSplitter && recommendedSplitterInfo ? (
              <Card style={{ marginBottom: 16 }}>
                <Row gutter={16}>
                  <Col span={19}>
                    <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                      <Space>
                        <Text strong>{recommendedSplitterInfo.name}</Text>
                        <Tag color="blue">推荐</Tag>
                      </Space>
                      {recommendedSplitterInfo.desc && (
                        <Text type="secondary">{recommendedSplitterInfo.desc}</Text>
                      )}
                      <div style={{ marginTop: 8 }}>
                        <Text strong style={{ fontSize: 12 }}>参数: </Text>
                        <div style={{ marginTop: 4 }}>
                          {renderParams(
                            selectedLoaderConfig.id || selectedLoaderConfig.name,
                            recommendedSplitter.id,
                            recommendedSplitterInfo.params || {},
                            false
                          )}
                        </div>
                      </div>
                    </Space>
                  </Col>
                  <Col span={5} style={{ textAlign: 'right', minWidth: 140 }}>
                    <Space direction="vertical" size="small" style={{ width: '100%' }}>
                      {!editingStates[`${selectedLoaderConfig.id || selectedLoaderConfig.name}-${recommendedSplitter.id}`]?.editing ? (
                        <Button
                          size="small"
                          icon={<EditOutlined />}
                          block
                          onClick={() => handleStartEdit(
                            selectedLoaderConfig.id || selectedLoaderConfig.name,
                            recommendedSplitter.id,
                            recommendedSplitterInfo.params || {}
                          )}
                          style={{
                            borderRadius: '6px',
                            height: '32px',
                            fontWeight: 500,
                          }}
                        >
                          编辑参数
                        </Button>
                      ) : (
                        <Space direction="vertical" size="small" style={{ width: '100%' }}>
                          <Button
                            size="small"
                            type="primary"
                            icon={<SaveOutlined />}
                            block
                            onClick={() => handleSaveParams(
                              selectedLoaderConfig.id || selectedLoaderConfig.name,
                              recommendedSplitter.id,
                              fileType
                            )}
                            style={{
                              borderRadius: '6px',
                              height: '32px',
                              fontWeight: 500,
                            }}
                          >
                            保存
                          </Button>
                          <Button
                            size="small"
                            block
                            onClick={() => handleCancelEdit(
                              selectedLoaderConfig.id || selectedLoaderConfig.name,
                              recommendedSplitter.id
                            )}
                            style={{
                              borderRadius: '6px',
                              height: '32px',
                            }}
                          >
                            取消
                          </Button>
                        </Space>
                      )}
                    </Space>
                  </Col>
                </Row>
              </Card>
            ) : (
              <Card>
                <Text type="secondary">该文件类型暂无切分策略配置</Text>
              </Card>
            )}

                      {splitters.length > 1 && (
              <>
                <Divider />
                <Title level={4}>其他可用的切分策略 ({splitters.length - 1}种)</Title>
                <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                  {splitters
                    .slice(1)  // 跳过第一个（推荐）
                    .map(splitter => {
                      const templateInfo = splitterMap[splitter.id] || {};
                      const splitterInfo = {
                        id: splitter.id,
                        name: templateInfo.display_name || splitter.id,
                        desc: templateInfo.description || '',
                        params: {
                          ...(templateInfo.template_params || {}),
                          ...(splitter.params || {}),
                        },
                      };
                      const editingKey = `${selectedLoaderConfig.id || selectedLoaderConfig.name}-${splitter.id}`;
                      const isEditing = editingStates[editingKey]?.editing;
                      return (
                        <Card key={splitter.id} size="small">
                          <Row gutter={16}>
                            <Col span={19}>
                              <Space direction="vertical" size="small" style={{ width: '100%' }}>
                                <Space>
                                  <Text strong>{splitterInfo.name}</Text>
                                </Space>
                                {splitterInfo.desc && (
                                  <Text type="secondary" style={{ fontSize: 12 }}>{splitterInfo.desc}</Text>
                                )}
                                <div style={{ marginTop: 4 }}>
                                  <Text strong style={{ fontSize: 11 }}>参数: </Text>
                                  <div style={{ marginTop: 4 }}>
                                    {renderParams(
                                      selectedLoaderConfig.id || selectedLoaderConfig.name,
                                      splitter.id,
                                      splitterInfo.params || {},
                                      false
                                    )}
                                  </div>
                                </div>
                              </Space>
                            </Col>
                            <Col span={5} style={{ textAlign: 'right', minWidth: 140 }}>
                              <Space direction="vertical" size="small" style={{ width: '100%' }}>
                                {!isEditing ? (
                                  <Button
                                    size="small"
                                    icon={<EditOutlined />}
                                    block
                                    onClick={() => handleStartEdit(
                                      selectedLoaderConfig.id || selectedLoaderConfig.name,
                                      splitter.id,
                                      splitterInfo.params || {}
                                    )}
                                    style={{
                                      borderRadius: '6px',
                                      height: '32px',
                                      fontWeight: 500,
                                    }}
                                  >
                                    编辑参数
                                  </Button>
                                ) : (
                                  <Space direction="vertical" size="small" style={{ width: '100%' }}>
                                    <Button
                                      size="small"
                                      type="primary"
                                      icon={<SaveOutlined />}
                                      block
                                      onClick={() => handleSaveParams(
                                        selectedLoaderConfig.id || selectedLoaderConfig.name,
                                        splitter.id,
                                        fileType
                                      )}
                                      style={{
                                        borderRadius: '6px',
                                        height: '32px',
                                        fontWeight: 500,
                                      }}
                                    >
                                      保存
                                    </Button>
                                    <Button
                                      size="small"
                                      block
                                      onClick={() => handleCancelEdit(
                                        selectedLoaderConfig.id || selectedLoaderConfig.name,
                                        splitter.id
                                      )}
                                      style={{
                                        borderRadius: '6px',
                                        height: '32px',
                                      }}
                                    >
                                      取消
                                    </Button>
                                  </Space>
                                )}
                              </Space>
                            </Col>
                          </Row>
                        </Card>
                      );
                    })}
                </Space>
              </>
            )}
          </div>
        </Content>
      </Layout>
    );
  };

  if (!loadingConfig) {
    return (
      <div>
        <Title level={2}>
          <FolderOpenOutlined /> 文档加载配置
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
          <FolderOpenOutlined /> 文档加载配置
        </Title>
      </div>
      <Card loading={loading} style={{ padding: 0 }}>
        {renderLoaderView()}
      </Card>
    </div>
  );
};

export default LoadingConfig;
